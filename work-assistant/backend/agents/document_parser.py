from typing import List, Dict, Any
import os
from pathlib import Path


class DocumentParserAgent:
    """文档解析 Agent - 负责 PDF/Word/图片/TXT 解析，提取文本内容

    这个 Agent 负责处理各种文档格式（PDF、Word、图片、TXT等），
    提取文本内容并返回结构化的文本块列表"""

    def __init__(self):
        """初始化文档解析 Agent"""
        self.name = "DocumentParserAgent"

        # 支持的文件扩展名
        self.supported_extensions = ['.pdf', '.doc', '.docx', '.txt', '.jpg', '.jpeg', '.png']

    def process(self, file_path: str) -> List[Dict[str, Any]]:
        """
        处理文档并返回结构化文本块列表

        参数:
            file_path (str): 要处理的文档文件路径

        返回:
            List[Dict[str, Any]]: 结构化的文本块列表
        """
        print(f"[{self.name}] 开始处理文档: {file_path}")

        # 检查文件是否存在
        if not os.path.exists(file_path):
            print(f"[{self.name}] 文件不存在: {file_path}")
            return []

        # 获取文件扩展名
        file_ext = Path(file_path).suffix.lower()

        # 根据文件类型选择解析方法
        if file_ext == '.pdf':
            return self._parse_pdf(file_path)
        elif file_ext in ['.doc', '.docx']:
            return self._parse_word(file_path)
        elif file_ext in ['.jpg', '.jpeg', '.png']:
            return self._parse_image(file_path)
        elif file_ext == '.txt':
            return self._parse_txt(file_path)
        else:
            print(f"[{self.name}] 不支持的文件类型: {file_ext}")
            return []

    def _parse_pdf(self, file_path: str) -> List[Dict[str, Any]]:
        """解析 PDF 文件"""
        chunks = []
        try:
            import pdfplumber

            with pdfplumber.open(file_path) as pdf:
                for page_num, page in enumerate(pdf.pages, start=1):
                    text = page.extract_text()
                    if text and text.strip():
                        # 按段落分割
                        paragraphs = [p.strip() for p in text.split('\n\n') if p.strip()]
                        for i, para in enumerate(paragraphs):
                            chunks.append({
                                "text": para,
                                "coordinates": {"page": page_num, "paragraph": i},
                                "type": "text",
                                "page": page_num
                            })

            print(f"[{self.name}] PDF 解析完成: {len(chunks)} 个文本块")
        except Exception as e:
            print(f"[{self.name}] PDF 解析失败: {e}")
            # 尝试备用方法
            chunks = self._parse_pdf_fallback(file_path)

        return chunks

    def _parse_pdf_fallback(self, file_path: str) -> List[Dict[str, Any]]:
        """PDF 解析备用方法"""
        chunks = []
        try:
            from pdfminer.high_level import extract_text

            text = extract_text(file_path)
            if text and text.strip():
                # 按段落分割
                paragraphs = [p.strip() for p in text.split('\n\n') if p.strip()]
                for i, para in enumerate(paragraphs):
                    chunks.append({
                        "text": para,
                        "coordinates": {"paragraph": i},
                        "type": "text",
                        "page": 1
                    })
            print(f"[{self.name}] PDF 备用解析完成: {len(chunks)} 个文本块")
        except Exception as e:
            print(f"[{self.name}] PDF 备用解析也失败: {e}")

        return chunks

    def _parse_word(self, file_path: str) -> List[Dict[str, Any]]:
        """解析 Word 文件 (.doc, .docx)"""
        chunks = []
        try:
            from docx import Document

            doc = Document(file_path)

            for i, para in enumerate(doc.paragraphs):
                text = para.text.strip()
                if text:
                    # 判断段落类型
                    para_type = "text"
                    if para.style.name.startswith('Heading'):
                        para_type = "title"

                    chunks.append({
                        "text": text,
                        "coordinates": {"paragraph": i},
                        "type": para_type,
                        "page": 1
                    })

            # 提取表格内容
            for table_idx, table in enumerate(doc.tables):
                table_text = []
                for row in table.rows:
                    row_text = [cell.text.strip() for cell in row.cells]
                    table_text.append(" | ".join(row_text))

                if table_text:
                    chunks.append({
                        "text": "\n".join(table_text),
                        "coordinates": {"table": table_idx},
                        "type": "table",
                        "page": 1
                    })

            print(f"[{self.name}] Word 解析完成: {len(chunks)} 个文本块")
        except Exception as e:
            print(f"[{self.name}] Word 解析失败: {e}")

        return chunks

    def _parse_image(self, file_path: str) -> List[Dict[str, Any]]:
        """解析图片文件 (使用 OCR)"""
        chunks = []
        try:
            from paddleocr import PaddleOCR

            # 初始化 OCR（使用轻量级模型，避免占用过多内存）
            ocr = PaddleOCR(use_angle_cls=True, lang='ch', use_gpu=False, show_log=False)

            result = ocr.ocr(file_path, cls=True)

            if result and result[0]:
                # 合并所有识别的文本
                all_text = []
                for line in result[0]:
                    if line and len(line) >= 2:
                        text = line[1][0] if isinstance(line[1], tuple) else str(line[1])
                        all_text.append(text)

                if all_text:
                    chunks.append({
                        "text": "\n".join(all_text),
                        "coordinates": {"ocr_result": True},
                        "type": "text",
                        "page": 1
                    })

            print(f"[{self.name}] 图片 OCR 解析完成: {len(chunks)} 个文本块")
        except Exception as e:
            print(f"[{self.name}] 图片 OCR 解析失败: {e}")

        return chunks

    def _parse_txt(self, file_path: str) -> List[Dict[str, Any]]:
        """解析 TXT 文件"""
        chunks = []
        try:
            # 尝试多种编码
            encodings = ['utf-8', 'gbk', 'gb2312', 'utf-16']
            text = None

            for encoding in encodings:
                try:
                    with open(file_path, 'r', encoding=encoding) as f:
                        text = f.read()
                    break
                except UnicodeDecodeError:
                    continue

            if text:
                # 按段落分割
                paragraphs = [p.strip() for p in text.split('\n\n') if p.strip()]

                # 如果没有双换行分段，则按单换行分
                if len(paragraphs) <= 1:
                    paragraphs = [p.strip() for p in text.split('\n') if p.strip()]

                for i, para in enumerate(paragraphs):
                    chunks.append({
                        "text": para,
                        "coordinates": {"paragraph": i},
                        "type": "text",
                        "page": 1
                    })

                print(f"[{self.name}] TXT 解析完成: {len(chunks)} 个文本块")
            else:
                print(f"[{self.name}] TXT 文件无法解码")

        except Exception as e:
            print(f"[{self.name}] TXT 解析失败: {e}")

        return chunks

    def validate_file(self, file_path: str) -> bool:
        """验证文件格式是否支持"""
        file_ext = Path(file_path).suffix.lower()
        return file_ext in self.supported_extensions
