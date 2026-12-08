"""执行新增外观净空检查并保存可复核结果。"""
import json
from pathlib import Path
import sys
from acceptance_check import geometry_audit

# 检查当前源码世界，不使用旧的几何结果。
result = geometry_audit(Path(__file__).resolve().parents[1])
Path(sys.argv[1]).write_text(json.dumps(result, ensure_ascii=False, indent=2))
print(json.dumps({'passed': result['passed'], 'boxes': len(result['boxes']),
                  'intersections': [r for r in result['boxes'] if r['wall_intersecting_triangles']],
                  'overlaps': result['cross_object_overlaps']}, ensure_ascii=False))
