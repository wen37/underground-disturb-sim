"""整理最终验收证据，检查碰撞语义和新增显示几何。"""
import hashlib
import json
from pathlib import Path
import sys
import xml.etree.ElementTree as ET
import numpy as np


def normalized(element):
    """规范化XML节点；输入元素；返回可比较结构。"""
    return (element.tag, sorted(element.attrib.items()), (element.text or '').strip(),
            [normalized(child) for child in element])


def collisions(path):
    """提取模型和链接坐标及碰撞定义；输入SDF；返回字典。"""
    result = {}
    world = ET.parse(path).getroot().find('world')
    for model in world.findall('model'):
        for link in model.findall('link'):
            for collision in link.findall('collision'):
                key = '/'.join([model.get('name'), link.get('name'), collision.get('name')])
                result[key] = [model.findtext('pose', ''), link.findtext('pose', ''), normalized(collision)]
    return result


def main():
    """检查最终数据与附加证据；输入成果和原验收目录；返回无。"""
    output, previous = map(Path, sys.argv[1:3])
    root = Path(__file__).resolve().parents[1]
    from audit_visual import read_run
    current = collisions(root/'worlds/heading_200m.sdf')
    old = collisions(previous/'acceptance.sdf')
    result = {'collision_definitions_unchanged': current == old,
              'collision_count': len(current), 'changed_collision_keys': [k for k in current if current[k] != old.get(k)]}
    # 实际时间回退日志中，第一条有效统计必须从1开始。
    reset = read_run(output/'reset_gui')
    result['clock_reset_events'] = list(reset.get('reset', {}).values())
    after = [r for r in reset['display'].values() if r['run'] == 1]
    result['after_reset_first'] = after[0] if after else None
    result['after_reset_stats_start_at_one'] = bool(after) and after[0]['stats']['n'] == 1
    result['after_reset_sample_order'] = all(a['stamp_ns'] < b['stamp_ns'] for a, b in zip(after, after[1:]))
    final, original = read_run(output/'final_gui'), read_run(output/'run1')
    common = set(final['display']) & set(original['display'])
    fields = ['truth', 'estimate', 'error_mm', 'valid', 'reason', 'stats']
    result['final_gui_common_samples'] = len(common)
    result['final_gui_changed_display_records'] = [key for key in common if any(final['display'][key][k] != original['display'][key][k] for k in fields)]
    pause = read_run(output/'pause_gui')
    result['pause_ui_status_events'] = list(pause.get('ui_status', {}).values())
    shared = set(pause['display']) & set(original['display'])
    result['pause_common_samples'] = len(shared)
    result['pause_changed_display_records'] = [key for key in shared if any(pause['display'][key][k] != original['display'][key][k] for k in fields)]
    # 最终源码清单用于后续复现，不把归档副本作为运行入口。
    result['source_sha256'] = {str(p.relative_to(root)): hashlib.sha256(p.read_bytes()).hexdigest()
                             for folder in ['scripts', 'src', 'launch', 'config', 'worlds']
                             for p in (root/folder).rglob('*') if p.is_file() and '__pycache__' not in str(p)}
    (output/'final_evidence.json').write_text(json.dumps(result, ensure_ascii=False, indent=2))
    print(json.dumps({k: v for k, v in result.items() if k != 'source_sha256'}, ensure_ascii=False, indent=2))


if __name__ == '__main__':
    main()
