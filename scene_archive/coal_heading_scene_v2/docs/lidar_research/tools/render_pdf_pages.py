"""将真实Word导出的PDF逐页渲染，供人工视觉核查。"""
import argparse
import json
from pathlib import Path
import pypdfium2 as pdfium

def main():
    """功能：生成逐页PNG与文本；入参为PDF和输出目录；返回无。"""
    parser=argparse.ArgumentParser();parser.add_argument('pdf',type=Path);parser.add_argument('output',type=Path)
    args=parser.parse_args();args.output.mkdir(parents=True,exist_ok=True)
    document=pdfium.PdfDocument(args.pdf)
    pages=[]
    # 150dpi逐页图用于检查中文、数学对象、代码和表格；页文本仅辅助定位。
    for index,page in enumerate(document):
        path=args.output/f'page-{index+1:02d}.png'
        page.render(scale=150/72).to_pil().save(path)
        text=page.get_textpage().get_text_range()
        (args.output/f'page-{index+1:02d}.txt').write_text(text,encoding='utf-8')
        pages.append({'page':index+1,'image':path.name,'characters':len(text)})
    (args.output/'pages.json').write_text(json.dumps(pages,ensure_ascii=False,indent=2),encoding='utf-8')
    print('PAGES',len(pages))

if __name__=='__main__':
    main()
