"""Initialize project-owned MySQL and Qdrant, with separate random credentials."""
from pathlib import Path
import json
import secrets
import subprocess
import sys
import time
import zipfile

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))
from kt.storage import CONFIG,MySQLDocuments
from kt.local_services import ensure_services


def main():
    mysql=ROOT/'.tools/mysql'
    if not (mysql/'bin/mysqld.exe').is_file():
        with zipfile.ZipFile(ROOT/'.tools/mysql-8.4.8.zip') as archive:
            if archive.testzip():raise RuntimeError('MySQL download failed CRC check')
            prefix='mysql-8.4.8-winx64/'
            for info in archive.infolist():
                if info.is_dir() or not info.filename.startswith(prefix):continue
                path=mysql/info.filename[len(prefix):]
                if not path.resolve().is_relative_to(mysql.resolve()):raise ValueError('Invalid archive path')
                path.parent.mkdir(parents=True,exist_ok=True)
                path.write_bytes(archive.read(info))
    admin_path=ROOT/'config/storage-admin.local.json'
    if CONFIG.is_file():
        cfg=json.loads(CONFIG.read_text('utf-8'))
    else:
        cfg={'backend':'file','mysql':{'managed':True,'host':'127.0.0.1','port':3306,
            'database':'kt_agent','user':'kt_app','password':secrets.token_urlsafe(32)},
            'qdrant':{'managed':True,'enabled':False,'url':'http://127.0.0.1:6333'}}
        CONFIG.write_text(json.dumps(cfg,indent=2),'utf-8')
    ini=ROOT/'config/mysql.local.ini'
    tmpdir=ROOT/'.tools/mysql-tmp';tmpdir.mkdir(parents=True,exist_ok=True)
    ini.write_text('[mysqld]\nbasedir='+mysql.as_posix()+'\ndatadir='+(ROOT/'data/mysql').as_posix()+
       '\ntmpdir='+tmpdir.as_posix()+'\nport=3306\nbind-address=127.0.0.1\nmysqlx=OFF\ncharacter-set-server=utf8mb4\n'+
       'collation-server=utf8mb4_unicode_ci\nmax_allowed_packet=128M\ninnodb_buffer_pool_size=128M\n'+
       'log-error='+(ROOT/'logs/mysql-error.log').as_posix()+'\n','utf-8')
    qdir=ROOT/'data/qdrant';qdir.mkdir(parents=True,exist_ok=True)
    (ROOT/'config/qdrant.local.yaml').write_text('log_level: INFO\ntelemetry_disabled: true\n'+
       'storage:\n  storage_path: '+json.dumps((qdir/'storage').as_posix())+'\n'+
       '  snapshots_path: '+json.dumps((qdir/'snapshots').as_posix())+'\n'+
       'service:\n  host: 127.0.0.1\n  http_port: 6333\n  grpc_port: 6334\n','utf-8')
    if not (ROOT/'data/mysql/mysql').is_dir():
        data_dir=ROOT/'data/mysql'
        if data_dir.is_dir() and any(data_dir.iterdir()):
            preserved=ROOT/'backups'/('mysql-initialization-failed-'+str(time.time_ns()))
            preserved.parent.mkdir(exist_ok=True)
            assert data_dir.resolve().is_relative_to(ROOT) and preserved.resolve().is_relative_to(ROOT)
            data_dir.rename(preserved)
        (ROOT/'logs').mkdir(exist_ok=True)
        result=subprocess.run([str(mysql/'bin/mysqld.exe'),'--defaults-file='+str(ini),
            '--initialize-insecure','--console'],capture_output=True,timeout=120)
        (ROOT/'logs/mysql-initialize.log').write_bytes(result.stdout+result.stderr)
        if result.returncode:raise RuntimeError('MySQL initialization failed; see logs/mysql-initialize.log')
    ensure_services(60)
    import pymysql
    admin=json.loads(admin_path.read_text('utf-8')) if admin_path.exists() else {'password':''}
    connection=pymysql.connect(host='127.0.0.1',port=3306,user='root',password=admin['password'])
    try:
        with connection.cursor() as cur:
            if not admin['password']:
                admin={'password':secrets.token_urlsafe(40)}
                # Save recovery credentials before the ALTER; restart can retry safely.
                admin_path.write_text(json.dumps(admin),'utf-8')
                cur.execute("ALTER USER 'root'@'localhost' IDENTIFIED BY %s",(admin['password'],))
            cur.execute('CREATE DATABASE IF NOT EXISTS kt_agent CHARACTER SET utf8mb4 COLLATE utf8mb4_unicode_ci')
            cur.execute("CREATE USER IF NOT EXISTS 'kt_app'@'127.0.0.1' IDENTIFIED BY %s",(cfg['mysql']['password'],))
            cur.execute("GRANT SELECT,INSERT,UPDATE,DELETE,CREATE,INDEX ON kt_agent.* TO 'kt_app'@'127.0.0.1'")
        connection.commit()
    finally:connection.close()
    MySQLDocuments(cfg['mysql']).initialize()
    print('MYSQL_AND_QDRANT_READY (credentials saved locally; not printed)',flush=True)


if __name__=='__main__':main()
