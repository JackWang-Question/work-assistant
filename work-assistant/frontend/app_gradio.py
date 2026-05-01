#!/usr/bin/env python3
"""
Gradio 前端界面 - 办公智能助手

运行方式：
    python frontend/app_gradio.py
"""

import gradio as gr
import requests

# API 配置
API_BASE = "http://localhost:8000/api/v1"


# ==================== API 调用函数 ====================

def api_get(endpoint: str, timeout: float = 5.0) -> dict:
    """GET 请求"""
    try:
        r = requests.get(f"{API_BASE}{endpoint}", timeout=timeout)
        if r.status_code == 200:
            return r.json()
        return {"status": "error", "message": f"HTTP {r.status_code}"}
    except Exception as e:
        return {"status": "error", "message": str(e)}


def api_post(endpoint: str, data: dict = None, files: dict = None, timeout: float = 30.0) -> dict:
    """POST 请求"""
    try:
        r = requests.post(f"{API_BASE}{endpoint}", data=data, files=files, timeout=timeout)
        if r.status_code == 200:
            return r.json()
        return {"status": "error", "message": f"HTTP {r.status_code}"}
    except Exception as e:
        return {"status": "error", "message": str(e)}


def api_delete(endpoint: str, timeout: float = 10.0) -> dict:
    """DELETE 请求"""
    try:
        r = requests.delete(f"{API_BASE}{endpoint}", timeout=timeout)
        if r.status_code == 200:
            return r.json()
        return {"status": "error", "message": f"HTTP {r.status_code}"}
    except Exception as e:
        return {"status": "error", "message": str(e)}


# ==================== 全局状态 ====================
selected_doc_id = {"stored_name": None}


# ==================== 业务函数 ====================

def check_backend():
    """检查后端状态"""
    result = api_get("/metrics", timeout=2.0)
    return "✅ 后端已连接" if result.get("status") == "success" else "❌ 无法连接后端"


def get_documents():
    """获取文档数据"""
    result = api_get("/documents")
    if result.get("status") != "success":
        return []
    return result.get("data", {}).get("documents", [])


def get_document_data():
    """获取文档列表数据"""
    docs = get_documents()
    if not docs:
        return []

    data = []
    for d in docs:
        stored = d.get("stored_name", "")
        orig = d.get("original_name", stored)
        sz = d["size"] / 1024
        sz_str = f"{sz:.1f} KB" if sz < 1024 else f"{sz/1024:.1f} MB"
        tm = d.get("upload_time", "")[:10]
        data.append([orig, sz_str, tm, stored])
    return data


def refresh_table():
    """刷新文档表格"""
    return gr.Dataframe(value=get_document_data())


def on_select_row(evt: gr.SelectData):
    """选择行时记录存储ID"""
    global selected_doc_id
    data = get_document_data()
    if evt.index and evt.index[0] < len(data):
        selected_doc_id["stored_name"] = data[evt.index[0]][3]
        orig = data[evt.index[0]][0]
        return f"已选择: {orig}"
    return "未选择文档"


def delete_selected():
    """删除选中的文档"""
    global selected_doc_id
    stored_name = selected_doc_id.get("stored_name")
    if not stored_name:
        return "请先点击表格选择要删除的文档", refresh_table()

    result = api_delete(f"/documents/{stored_name}")
    if result.get("status") == "success":
        orig = result.get("data", {}).get("original_name", stored_name)
        selected_doc_id["stored_name"] = None
        return f"✅ 已删除: {orig}", refresh_table()
    return f"❌ 删除失败: {result.get('message', '未知错误')}", refresh_table()


def upload_file(file):
    """上传文档"""
    if file is None:
        return "请选择文件", refresh_table()

    with open(file.name, 'rb') as f:
        filename = file.name.split('/')[-1].split('\\')[-1]
        files = {'file': (filename, f)}
        result = api_post("/upload", files=files, timeout=60.0)

    if result.get("status") == "success":
        orig = result.get("data", {}).get("original_name", filename)
        return f"✅ 上传成功: {orig}", refresh_table()
    return f"❌ 上传失败: {result.get('message', '未知错误')}", refresh_table()


def query_question(question, history):
    """查询问答"""
    if not question or not question.strip():
        return history, "", ""

    result = api_post("/query", data={"question": question.strip()})

    if result.get("status") != "success":
        return history + [[question, f"❌ 查询失败: {result.get('message', '未知错误')}"]], "", ""

    data = result.get("data", {})
    answer = data.get("answer", "")

    # 构建回复
    reply = f"**答案:**\n\n{answer}"

    # 添加来源
    sources = data.get("sources", [])
    if sources:
        reply += "\n\n---\n\n**📚 参考来源:**\n"
        for i, s in enumerate(sources, 1):
            md = s.get("metadata", {})
            txt = s.get("text", "")
            dist = s.get("distance", 0)
            sim = max(0, (1 - dist) * 100)
            src = md.get("source", "未知")
            pg = md.get("page", "N/A")
            reply += f"\n**来源 {i}:** {src} (页码: {pg}, 相似度: {sim:.1f}%)\n> {txt[:200]}{'...' if len(txt)>200 else ''}\n"

    if data.get("cached"):
        reply += "\n\n*⚡ 结果来自缓存*"

    trace_id = data.get("trace_id", "")

    return history + [[question, reply]], "", trace_id


def get_trace(trace_id):
    """查询轨迹"""
    if not trace_id or not trace_id.strip():
        return "请输入轨迹ID"

    result = api_get(f"/trace/{trace_id.strip()}")
    if result.get("status") == "success":
        import json
        return f"```json\n{json.dumps(result.get('data', {}), ensure_ascii=False, indent=2)}\n```"
    return f"查询失败: {result.get('message', '未知错误')}"


def get_metrics():
    """获取系统指标"""
    result = api_get("/metrics")
    if result.get("status") != "success":
        return "获取指标失败"

    m = result.get("data", {})
    total = max(m.get("total_traces", 1), 1)

    return f"""
| 指标 | 值 |
|------|------|
| 总轨迹数 | {m.get('total_traces', 0)} |
| 成功轨迹 | {m.get('successful_traces', 0)} |
| 失败轨迹 | {m.get('failed_traces', 0)} |
| 成功率 | {m.get('successful_traces', 0) / total * 100:.1f}% |
| 平均耗时 | {m.get('avg_duration', 0):.2f}s |
"""


def get_cache_stats():
    """获取缓存状态"""
    result = api_get("/cache/stats")
    if result.get("status") != "success":
        return "获取缓存状态失败"

    cs = result.get("data", {})
    return f"""
| 缓存类型 | 已用 | 最大 |
|---------|------|------|
| 查询缓存 | {cs['query_cache']['size']} | {cs['query_cache']['max_size']} |
| 向量缓存 | {cs['vector_cache']['size']} | {cs['vector_cache']['max_size']} |
| 嵌入缓存 | {cs['embedding_cache']['size']} | {cs['embedding_cache']['max_size']} |
"""


# ==================== Gradio 界面 ====================

def create_ui():
    """创建 Gradio 界面"""

    with gr.Blocks(title="办公智能助手") as app:
        gr.Markdown("# 🤖 办公智能助手\n基于多 Agent 协作的文档问答系统")

        gr.Textbox(label="后端状态", value=check_backend(), interactive=False)

        with gr.Tabs():
            # ==================== 文档上传 ====================
            with gr.TabItem("📄 文档上传"):
                with gr.Row():
                    with gr.Column(scale=1):
                        file_input = gr.File(label="上传文档", file_types=[".pdf", ".doc", ".docx", ".txt", ".jpg", ".png"])
                        upload_btn = gr.Button("📤 上传", variant="primary")
                        upload_result = gr.Textbox(label="结果", interactive=False, lines=2)

                    with gr.Column(scale=2):
                        gr.Markdown("### 📁 已上传文档")
                        doc_table = gr.Dataframe(
                            value=get_document_data(),
                            headers=["文件名", "大小", "上传时间", "存储ID"],
                            interactive=False,
                            wrap=True
                        )
                        select_status = gr.Textbox(label="选择状态", value="点击表格选择要删除的文档", interactive=False)
                        with gr.Row():
                            delete_btn = gr.Button("🗑️ 删除选中", variant="secondary")
                            refresh_btn = gr.Button("🔄 刷新列表")

                upload_btn.click(upload_file, inputs=[file_input], outputs=[upload_result, doc_table])
                refresh_btn.click(refresh_table, outputs=[doc_table])
                doc_table.select(on_select_row, outputs=[select_status])
                delete_btn.click(delete_selected, outputs=[upload_result, doc_table])

            # ==================== 问答查询 ====================
            with gr.TabItem("💬 问答查询"):
                chatbot = gr.Chatbot(label="对话", height=400)
                question_input = gr.Textbox(label="输入问题", placeholder="例如：这份合同的主要条款是什么？", lines=2)
                trace_output = gr.Textbox(label="轨迹ID", interactive=False)

                with gr.Row():
                    submit_btn = gr.Button("🚀 提交查询", variant="primary")
                    clear_btn = gr.Button("🗑️ 清空对话")

                submit_btn.click(query_question, inputs=[question_input, chatbot], outputs=[chatbot, question_input, trace_output])
                clear_btn.click(lambda: ([], "", ""), inputs=None, outputs=[chatbot, question_input, trace_output])

                # 轨迹查询
                gr.Markdown("---")
                trace_input = gr.Textbox(label="查询执行轨迹", placeholder="输入轨迹ID")
                trace_btn = gr.Button("查询轨迹")
                trace_result = gr.Markdown(label="轨迹详情")
                trace_btn.click(get_trace, inputs=[trace_input], outputs=[trace_result])

            # ==================== 系统监控 ====================
            with gr.TabItem("📊 系统监控"):
                refresh_all_btn = gr.Button("🔄 刷新", variant="primary")

                gr.Markdown("### 系统指标")
                metrics_md = gr.Markdown(value=get_metrics())

                gr.Markdown("### 缓存状态")
                cache_md = gr.Markdown(value=get_cache_stats())

                def refresh_all():
                    return get_metrics(), get_cache_stats(), refresh_table()

                refresh_all_btn.click(refresh_all, outputs=[metrics_md, cache_md, doc_table])

        gr.Markdown("---")
        gr.Markdown("*办公智能助手 - 多Agent协作文档问答系统*")

    return app


if __name__ == "__main__":
    app = create_ui()
    app.launch(
        server_name="127.0.0.1",
        server_port=7860,
        debug=True  # 开启调试模式，支持热加载
    )
