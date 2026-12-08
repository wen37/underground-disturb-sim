"""利用空闲隔离域提前执行末组，主批次稍后复用已通过结果。"""
from concurrent.futures import ThreadPoolExecutor
import json
from pathlib import Path
import subprocess
import sys
from batch import jobs
from audit_run import audit


def main():
    """执行预先确定的末组；输入结果根目录；返回无。"""
    root=Path(sys.argv[1])
    cfg=json.loads((root/'snapshot/config/heading_reference.json').read_text())
    selected=[j for j in jobs() if j['group']=='G5_double'][::-1]

    def worker(index):
        """处理末组分片；输入工作编号；返回无。"""
        for config in selected[index::4]:
            out=root/'runs'/f"{config['group']}_seed{config['seed']:02d}"
            if out.exists():
                continue
            subprocess.run([sys.executable,str(Path(__file__).with_name('run_one.py')),'--out',str(out),
                            '--config',json.dumps(config),'--worker',str(index+4)],check=True)
            audit(out,cfg)
            print('TAIL_PASS',out.name,flush=True)

    with ThreadPoolExecutor(max_workers=4) as pool:
        list(pool.map(worker,range(4)))


if __name__=='__main__':
    main()
