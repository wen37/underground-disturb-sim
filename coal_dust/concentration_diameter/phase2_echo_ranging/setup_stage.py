"""一次性建立阶段2输入快照；仅首次部署使用。"""
from pathlib import Path
import hashlib
import json
import shutil


def main():
    """从已知通过验证的运行复制输入；无入参；返回无。"""
    root = Path(__file__).resolve().parent
    source = root.parent/'tests/output/20261126T073930Z_96fe3c40'
    target = root/'inputs'
    target.mkdir(exist_ok=False)
    assert json.loads((source/'checks.json').read_text())['passed']
    mapping = {'stage1_results.csv':'results.csv', 'effective_material.yaml':'config_snapshot/effective_material.yaml',
               'stage1_experiment.yaml':'config_snapshot/experiment.yaml', 'stage1_checks.json':'checks.json',
               'stage1_manifest.json':'manifest.json'}
    for dest, src in mapping.items():
        shutil.copy2(source/src, target/dest)
    provenance = dict(source_run='../tests/output/20261126T073930Z_96fe3c40',
                      selected_reason='48工况、合成材料匹配且checks通过；不按修改时间选择',
                      nature='合成参数模型计算数据',
                      sha256={name:hashlib.sha256((target/name).read_bytes()).hexdigest() for name in mapping})
    (target/'provenance.json').write_text(json.dumps(provenance,ensure_ascii=False,indent=2))


if __name__ == '__main__':
    main()
