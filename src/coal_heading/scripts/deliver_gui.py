"""保存说明、截图和录像抽帧，整理可复现交付文件。"""
from pathlib import Path
import json
import shutil
import sys
import cv2


def main():
    """整理交付；输入输出目录及说明源文件；返回无。"""
    output, document = map(Path, sys.argv[1:3])
    root = Path(__file__).resolve().parents[1]
    text = document.read_text().replace('`missing_pair_gui/`：暂停数据流/恢复的补充检查', '`pause_gui/`：暂停数据流/恢复的补充检查')
    (root/'GUI_ACCEPTANCE.md').write_text(text)
    (output/'验收报告.md').write_text(text)
    readme = root/'README.md'
    existing = readme.read_text()
    if 'GUI_ACCEPTANCE.md' not in existing:
        readme.write_text(existing + '\n\n## 模型与GUI验收（2026-11-18）\n\n已增加Gazebo设备外观、RViz测量显示和严格时间配对误差面板。默认启动包含GUI。完整启动方式、六组工况、实际结果和限制见 [GUI_ACCEPTANCE.md](GUI_ACCEPTANCE.md)。\n')
    # 抽取实际录像最后一帧，作为恢复状态证据；不修改任何图像内容。
    video = cv2.VideoCapture(str(output/'final_gui/live_panel.mp4'))
    frame_count = int(video.get(cv2.CAP_PROP_FRAME_COUNT))
    video.set(cv2.CAP_PROP_POS_FRAMES, frame_count-1)
    okay, frame = video.read()
    if not okay:
        raise RuntimeError('无法解码交付视频最后一帧')
    cv2.imwrite(str(output/'panel_recovery.png'), frame)
    video.release()
    # 仅清理本轮明确创建的一次性补丁脚本，保留运行及检查入口。
    for name in ['finalize_gui.py', 'extend_geometry.py', 'fix_stale.py']:
        (root/'scripts'/name).unlink(missing_ok=True)
    print('交付报告、README与恢复帧已保存；视频帧数：', frame_count)


if __name__ == '__main__':
    main()
