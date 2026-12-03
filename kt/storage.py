"""MySQL document persistence for the existing single-process domain services.

StatePath keeps business path keys stable while JSON/JSONL contents live in
MySQL. Images, uploads, model assets, secrets and source files remain files.
There is no filesystem fallback when MySQL is enabled: migrate before cutover.
"""
from __future__ import annotations

from contextlib import contextmanager
import fnmatch
import hashlib
import io
import json
import os
from pathlib import Path as FilePath
import threading
from types import SimpleNamespace

ROOT = FilePath(__file__).resolve().parents[1]
DATA_ROOT = ROOT / 'data'
CONFIG = ROOT / 'config/storage.local.json'


class StorageUnavailable(RuntimeError):
    """Never reinterpret a database failure as missing or empty application state."""


def settings() -> dict:
    path = FilePath(os.environ.get('KT_STORAGE_CONFIG') or CONFIG)
    cfg = json.loads(path.read_text('utf-8-sig')) if path.is_file() else {}
    if os.environ.get('KT_STORAGE_BACKEND'):
        cfg['backend'] = os.environ['KT_STORAGE_BACKEND']
    return cfg


def state_key(path) -> str | None:
    try:
        relative = FilePath(path).resolve().relative_to(DATA_ROOT.resolve())
    except ValueError:
        return None
    if relative.suffix not in ('.json', '.jsonl'):
        return None
    parts = relative.parts
    mutable = {'users.json','classes.json','sessions.json','settings.json','model_config.json'}
    trees = {'students','classroom','content','runtime','memory','tutor_sessions','storage-integration'}
    return relative.as_posix() if (len(parts)==1 and parts[0] in mutable) or parts[0] in trees else None


def mysql_enabled(path=None) -> bool:
    return (path is None or state_key(path) is not None) and settings().get('backend') == 'mysql'


def _uid(key):
    return hashlib.sha256(key.encode('utf-8')).hexdigest()


def _metadata(key, payload):
    parts = key.split('/')
    owner = parts[1] if parts[0] in ('students','memory','tutor_sessions') and len(parts)>1 else ''
    if isinstance(payload,dict):
        owner = payload.get('owner') or payload.get('actor') or owner
        owner = (payload.get('lesson') or {}).get('owner') or owner
    return parts[0], str(owner or '')[:191]


class MySQLDocuments:
    def __init__(self, config=None):
        self.config = config or settings().get('mysql', {})

    @contextmanager
    def connect(self):
        import pymysql
        try:
            conn = pymysql.connect(host=self.config.get('host','127.0.0.1'),
                port=int(self.config.get('port',3306)),user=self.config['user'],
                password=self.config['password'],database=self.config.get('database','kt_agent'),
                charset='utf8mb4',autocommit=False,connect_timeout=8,read_timeout=30,write_timeout=30)
        except pymysql.MySQLError as exc:
            raise StorageUnavailable('MySQL 连接失败，请检查本地数据库服务') from exc
        try:
            yield conn
            conn.commit()
        except BaseException as exc:
            conn.rollback()
            if isinstance(exc,pymysql.MySQLError):
                raise StorageUnavailable('MySQL 读写失败，请检查数据库日志') from exc
            raise
        finally:conn.close()

    def initialize(self):
        with self.connect() as conn, conn.cursor() as cur:
            cur.execute('''CREATE TABLE IF NOT EXISTS app_documents (
                id CHAR(64) CHARACTER SET ascii PRIMARY KEY,
                path VARCHAR(1024) CHARACTER SET utf8mb4 COLLATE utf8mb4_bin NOT NULL,
                namespace VARCHAR(64) NOT NULL, owner_id VARCHAR(191) NOT NULL DEFAULT '',
                payload JSON NOT NULL, deleted BOOLEAN NOT NULL DEFAULT FALSE,
                revision BIGINT NOT NULL DEFAULT 1,
                updated_at TIMESTAMP(6) NOT NULL DEFAULT CURRENT_TIMESTAMP(6) ON UPDATE CURRENT_TIMESTAMP(6),
                INDEX ix_namespace_owner(namespace,owner_id)) ENGINE=InnoDB''')
            cur.execute('''CREATE TABLE IF NOT EXISTS storage_migrations (
                name VARCHAR(191) PRIMARY KEY, report JSON NOT NULL,
                completed_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP) ENGINE=InnoDB''')

    def get(self,key):
        with self.connect() as conn,conn.cursor() as cur:
            cur.execute('SELECT payload,deleted,revision,UNIX_TIMESTAMP(updated_at) FROM app_documents WHERE id=%s',(_uid(key),))
            row=cur.fetchone()
        if not row or row[1]:return None
        value=json.loads(row[0]) if isinstance(row[0],str) else row[0]
        # MySQL's native JSON number formatting can round doubles. Preserve
        # serialized JSON inside an envelope so ELM hash chains remain exact.
        if isinstance(value,dict) and value.get('__kt_format__')=='json-v1':
            value=json.loads(value['text'])
        elif isinstance(value,dict) and value.get('__kt_format__')=='jsonl-v1':
            value=[json.loads(line) for line in value['lines']]
        return value,int(row[2]),float(row[3])

    def put(self,key,payload,only_missing=False):
        namespace,owner=_metadata(key,payload)
        if key.endswith('.jsonl'):
            envelope={'__kt_format__':'jsonl-v1','lines':[json.dumps(row,ensure_ascii=False,allow_nan=False) for row in payload]}
        else:
            envelope={'__kt_format__':'json-v1','text':json.dumps(payload,ensure_ascii=False,allow_nan=False)}
        encoded=json.dumps(envelope,ensure_ascii=False)
        with self.connect() as conn,conn.cursor() as cur:
            sql='''INSERT INTO app_documents(id,path,namespace,owner_id,payload) VALUES(%s,%s,%s,%s,%s)'''
            if only_missing:
                sql+=' ON DUPLICATE KEY UPDATE id=id'
            else:
                sql+=' ON DUPLICATE KEY UPDATE payload=VALUES(payload),owner_id=VALUES(owner_id),deleted=FALSE,revision=revision+1'
            cur.execute(sql,(_uid(key),key,namespace,owner,encoded))

    def append(self,key,value):
        namespace,owner=_metadata(key,value)
        with self.connect() as conn,conn.cursor() as cur:
            cur.execute('''INSERT INTO app_documents(id,path,namespace,owner_id,payload)
                VALUES(%s,%s,%s,%s,JSON_OBJECT('__kt_format__','jsonl-v1','lines',JSON_ARRAY()))
                ON DUPLICATE KEY UPDATE id=id''',(_uid(key),key,namespace,owner))
            cur.execute('''UPDATE app_documents SET payload=IF(deleted,
                JSON_OBJECT('__kt_format__','jsonl-v1','lines',JSON_ARRAY(%s)),
                JSON_ARRAY_APPEND(payload,'$.lines',%s)),deleted=FALSE,revision=revision+1 WHERE id=%s''',
                (json.dumps(value,ensure_ascii=False),json.dumps(value,ensure_ascii=False),_uid(key)))

    def keys(self,prefix=''):
        # Escape SQL wildcard characters; usernames may contain underscores.
        escaped=prefix.replace('!','!!').replace('%','!%').replace('_','!_')
        with self.connect() as conn,conn.cursor() as cur:
            cur.execute("SELECT path FROM app_documents WHERE deleted=FALSE AND path LIKE %s ESCAPE '!'",(escaped+'%',))
            return [row[0] for row in cur.fetchall()]

    def delete(self,key):
        with self.connect() as conn,conn.cursor() as cur:
            cur.execute('UPDATE app_documents SET deleted=TRUE,revision=revision+1 WHERE id=%s',(_uid(key),))


class _StateStream(io.StringIO):
    def __init__(self,path,mode):
        self.path,self.mode=path,mode
        initial=path.read_text('utf-8') if ('r' in mode or '+' in mode) and path.exists() else ''
        super().__init__(initial)
    def close(self):
        if not self.closed and any(c in self.mode for c in 'wa+'):
            value=self.getvalue()
            if 'a' in self.mode:
                for line in value.splitlines():
                    if line.strip():MySQLDocuments().append(state_key(self.path),json.loads(line))
            else:self.path.write_text(value,'utf-8')
        super().close()
    def flush(self):pass
    def fileno(self):
        raise io.UnsupportedOperation('MySQL stream has no filesystem descriptor')


class StatePath(type(FilePath())):
    """Explicit state-path adapter. Outside data state namespaces it is a normal Path."""
    def exists(self,*,follow_symlinks=True):
        if mysql_enabled(self):return MySQLDocuments().get(state_key(self)) is not None
        return super().exists()

    def is_file(self,*,follow_symlinks=True):
        if mysql_enabled(self):return self.exists()
        return super().is_file()

    def read_text(self,encoding=None,errors=None,**kwargs):
        if not mysql_enabled(self):return super().read_text(encoding=encoding,errors=errors,**kwargs)
        row=MySQLDocuments().get(state_key(self))
        if row is None:raise FileNotFoundError(str(self))
        payload=row[0]
        if self.suffix=='.jsonl':return ''.join(json.dumps(value,ensure_ascii=False)+'\n' for value in payload)
        return json.dumps(payload,ensure_ascii=False)

    def write_text(self,data,encoding=None,errors=None,newline=None):
        if not mysql_enabled(self):return super().write_text(data,encoding=encoding,errors=errors,newline=newline)
        payload=[json.loads(line) for line in data.splitlines() if line.strip()] if self.suffix=='.jsonl' else json.loads(data)
        MySQLDocuments().put(state_key(self),payload)
        return len(data)

    def open(self,mode='r',buffering=-1,encoding=None,errors=None,newline=None):
        if mysql_enabled(self):
            if 'b' in mode:raise ValueError('Binary I/O is not supported for MySQL state')
            return _StateStream(self,mode)
        return super().open(mode,buffering,encoding,errors,newline)

    def stat(self,*,follow_symlinks=True):
        if not mysql_enabled(self):return super().stat(follow_symlinks=follow_symlinks)
        row=MySQLDocuments().get(state_key(self))
        if not row:raise FileNotFoundError(str(self))
        return SimpleNamespace(st_mtime=row[2],st_size=len(json.dumps(row[0])),st_mtime_ns=int(row[2]*1e9))

    def unlink(self,missing_ok=False):
        if mysql_enabled(self):
            if not missing_ok and not self.exists():raise FileNotFoundError(str(self))
            MySQLDocuments().delete(state_key(self));return
        return super().unlink(missing_ok=missing_ok)

    def replace(self,target):
        target=StatePath(target)
        if mysql_enabled(target):
            target.write_text(self.read_text('utf-8'),'utf-8')
            self.unlink()
            return target
        return super().replace(target)

    def glob(self,pattern,**kwargs):
        if settings().get('backend')!='mysql':
            yield from super().glob(pattern,**kwargs);return
        try:relative=FilePath(self).resolve().relative_to(DATA_ROOT.resolve()).as_posix()
        except ValueError:
            yield from super().glob(pattern,**kwargs);return
        prefix='' if relative=='.' else relative+'/'
        output={}
        for key in MySQLDocuments().keys(prefix):
            tail=key[len(prefix):]
            if '/' not in tail and fnmatch.fnmatchcase(tail,str(pattern)):
                output[tail]=StatePath(DATA_ROOT/key)
            if str(pattern)=='*' and '/' in tail:
                child=tail.split('/')[0];output[child]=self/child
        for path in super().glob(pattern,**kwargs):
            # Never resurrect deleted DB documents from retained backup files.
            if state_key(path) is None:output.setdefault(path.name,path)
        yield from sorted(output.values(),key=str)


def delete_state_tree(path):
    """Delete DB records for a directory before removing its file uploads."""
    path=FilePath(path).resolve()
    if settings().get('backend')=='mysql' and path.is_relative_to(DATA_ROOT.resolve()):
        prefix=path.relative_to(DATA_ROOT.resolve()).as_posix()+'/'
        store=MySQLDocuments()
        for key in store.keys(prefix):store.delete(key)


def state_path(path):
    return StatePath(path)
