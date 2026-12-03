"""Start only this project's portable services; do not change Windows services."""
import json
import os
from pathlib import Path
import socket
import subprocess
import time

from kt.storage import ROOT,settings


def listening(host,port):
    try:
        with socket.create_connection((host,int(port)),timeout=1):return True
    except OSError:return False


def _start(binary,args,logfile):
    logfile.parent.mkdir(parents=True,exist_ok=True)
    with logfile.open('ab') as stream:
        process=subprocess.Popen([str(binary),*args],cwd=str(ROOT),stdout=stream,stderr=stream,
            creationflags=getattr(subprocess,'CREATE_NO_WINDOW',0))
    return process


def ensure_services(timeout=45):
    cfg=settings()
    services=[]
    if cfg.get('mysql',{}).get('managed'):
        mysql=cfg['mysql'];host=mysql.get('host','127.0.0.1');port=mysql.get('port',3306)
        services.append(('mysql',host,port,ROOT/'.tools/mysql/bin/mysqld.exe',
                         ['--defaults-file='+str(ROOT/'config/mysql.local.ini')]))
    if cfg.get('qdrant',{}).get('managed'):
        services.append(('qdrant','127.0.0.1',6333,ROOT/'.tools/qdrant/qdrant.exe',
                         ['--config-path',str(ROOT/'config/qdrant.local.yaml')]))
    started={}
    for name,host,port,binary,args in services:
        if listening(host,port):continue
        if not binary.is_file():raise RuntimeError(name+' portable binary is missing')
        process=_start(binary,args,ROOT/'logs'/('storage-'+name+'.log'))
        deadline=time.monotonic()+timeout
        while time.monotonic()<deadline:
            if listening(host,port):break
            if process.poll() is not None:raise RuntimeError(name+' stopped; see logs/storage-'+name+'.log')
            time.sleep(.25)
        else:raise RuntimeError(name+' startup timed out')
        started[name]=process.pid
    if started:
        path=ROOT/'runtime/storage-pids.json';path.parent.mkdir(parents=True,exist_ok=True)
        path.write_text(json.dumps(started),'utf-8')
    return {'mysql':listening('127.0.0.1',cfg.get('mysql',{}).get('port',3306)),
            'qdrant':listening('127.0.0.1',6333)}
