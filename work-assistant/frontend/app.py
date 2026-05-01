#!/usr/bin/env python3
"""
Streamlit 前端界面 - 办公智能助手
"""

import streamlit as st
import requests
import time
from datetime import datetime

# 页面配置
st.set_page_config(page_title="办公智能助手", page_icon="🤖", layout="wide")

st.title("🤖 办公智能助手")
st.write("基于多 Agent 协作的文档问答系统")

# ==================== Session State 初始化 ====================
for key, default in [
    ('query_history', []),
    ('uploader_key', 0),
    ('cached_documents', []),
    ('documents_cache_time', 0),
    ('backend_status', None),
    ('backend_status_time', 0),
    ('api_base_url', 'http://localhost:8000/api/v1'),
]:
    if key not in st.session_state:
        st.session_state[key] = default

# ==================== 侧边栏 ====================
with st.sidebar:
    st.header("系统设置")

    # API 地址
    new_url = st.text_input("API 地址", value=st.session_state.api_base_url)
    if new_url != st.session_state.api_base_url:
        st.session_state.api_base_url = new_url
        st.session_state.backend_status_time = 0

    # 后端状态（缓存30秒）
    if time.time() - st.session_state.backend_status_time > 30:
        try:
            r = requests.get(f"{st.session_state.api_base_url}/metrics", timeout=2)
            st.session_state.backend_status = r.status_code == 200
        except:
            st.session_state.backend_status = False
        st.session_state.backend_status_time = time.time()

    if st.session_state.backend_status:
        st.success("✅ 后端已连接")
    else:
        st.error("❌ 无法连接")

    st.markdown("---")
    st.header("帮助")
    st.write("1. 上传文档文件")
    st.write("2. 等待处理完成")
    st.write("3. 提出问题查询")
    st.write("4. 查看结果")

    # 查询历史
    st.markdown("---")
    st.header("📝 查询历史")
    if st.session_state.query_history:
        if st.button("清空历史", key="clear_hist"):
            st.session_state.query_history = []
            st.rerun()
        for i, h in enumerate(st.session_state.query_history[:10]):
            txt = h['question'][:20] + "..." if len(h['question']) > 20 else h['question']
            if st.button(f"📋 {txt}", key=f"hist_{i}"):
                st.session_state.prefill = h['question']
                st.rerun()
    else:
        st.info("暂无历史")

    # 轨迹查询
    st.markdown("---")
    st.header("执行轨迹")
    tid = st.text_input("轨迹ID", key="trace_input")
    if st.button("查询", key="trace_btn") and tid:
        try:
            r = requests.get(f"{st.session_state.api_base_url}/trace/{tid}")
            if r.status_code == 200:
                st.json(r.json().get("data", {}))
        except Exception as e:
            st.error(str(e))

# ==================== 选项卡 ====================
tab1, tab2, tab3 = st.tabs(["文档上传", "问答查询", "系统监控"])

# ==================== 文档上传 ====================
with tab1:
    st.header("📄 文档上传")

    # 上传组件
    f = st.file_uploader(
        "选择文档",
        type=["pdf", "doc", "docx", "txt", "jpg", "png"],
        key=f"up_{st.session_state.uploader_key}"
    )

    if f:
        key = f"{f.name}_{f.size}"
        if not st.session_state.get(f"done_{key}"):
            with st.spinner("处理中..."):
                try:
                    r = requests.post(f"{st.session_state.api_base_url}/upload", files={"file": f})
                    if r.status_code == 200 and r.json()["status"] == "success":
                        st.success(f"✅ 上传成功: {r.json()['data'].get('original_name', f.name)}")
                        st.session_state[f"done_{key}"] = True
                        st.session_state.uploader_key += 1
                        st.session_state.documents_cache_time = 0
                        st.rerun()
                except Exception as e:
                    st.error(str(e))

    st.markdown("---")
    st.subheader("📁 已上传文档")

    # 刷新按钮
    if st.button("🔄 刷新", key="ref_docs"):
        st.session_state.documents_cache_time = 0
        st.rerun()

    # 获取文档列表（缓存5秒）
    if time.time() - st.session_state.documents_cache_time > 5:
        try:
            r = requests.get(f"{st.session_state.api_base_url}/documents", timeout=3)
            if r.status_code == 200:
                st.session_state.cached_documents = r.json().get("data", {}).get("documents", [])
                st.session_state.documents_cache_time = time.time()
        except:
            pass

    docs = st.session_state.cached_documents
    st.write(f"共 **{len(docs)}** 个文档")

    # 删除确认状态
    del_target = st.session_state.get("del_target")
    del_name = st.session_state.get("del_name", "")

    if docs:
        for d in docs:
            stored = d.get("stored_name", "")
            orig = d.get("original_name", stored)
            sz = d["size"] / 1024
            sz_str = f"{sz:.1f} KB" if sz < 1024 else f"{sz/1024:.1f} MB"
            tm = d.get("upload_time", "")[:10]

            # 如果是待删除项，显示确认按钮
            if del_target == stored:
                st.warning(f"⚠️ 确认删除 **{orig}**?")
                c1, c2 = st.columns(2)
                with c1:
                    if st.button("✅ 确认", key=f"conf_{stored}"):
                        try:
                            r = requests.delete(f"{st.session_state.api_base_url}/documents/{stored}", timeout=10)
                            if r.status_code == 200 and r.json()["status"] == "success":
                                st.toast(f"✅ 已删除: {orig}")
                                st.session_state.documents_cache_time = 0
                        except Exception as e:
                            st.error(f"删除失败: {e}")
                        finally:
                            st.session_state["del_target"] = None
                            st.session_state["del_name"] = None
                            st.rerun()
                with c2:
                    if st.button("❌ 取消", key=f"can_{stored}"):
                        st.session_state["del_target"] = None
                        st.session_state["del_name"] = None
                        st.rerun()
            else:
                # 正常显示行
                c1, c2, c3, c4 = st.columns([3, 1, 2, 1])
                c1.write(f"📄 **{orig}**")
                c2.write(sz_str)
                c3.write(tm)
                if c4.button("🗑️", key=f"del_{stored}"):
                    st.session_state["del_target"] = stored
                    st.session_state["del_name"] = orig
                    st.rerun()
    else:
        st.info("暂无文档")

# ==================== 问答查询 ====================
with tab2:
    st.header("💬 问答查询")

    q = st.text_input(
        "输入问题",
        value=st.session_state.pop("prefill", ""),
        placeholder="例如：合同的主要条款？",
        key="q_input"
    )

    if st.button("提交查询", key="submit_q"):
        if q:
            with st.spinner("查询中..."):
                try:
                    r = requests.post(f"{st.session_state.api_base_url}/query", data={"question": q})
                    if r.status_code == 200:
                        res = r.json()
                        if res["status"] == "success":
                            data = res["data"]
                            # 记录历史
                            st.session_state.query_history.insert(0, {
                                'question': q,
                                'timestamp': datetime.now().strftime('%H:%M:%S')
                            })
                            if len(st.session_state.query_history) > 50:
                                st.session_state.query_history = st.session_state.query_history[:50]

                            st.success("查询完成")
                            st.subheader("答案")
                            st.markdown(f"**{data['answer']}**")

                            if data.get('feedback'):
                                st.subheader("反馈")
                                st.write(data['feedback'])

                            srcs = data.get('sources', [])
                            if srcs:
                                st.subheader("📚 参考来源")
                                for i, s in enumerate(srcs):
                                    md = s.get('metadata', {})
                                    txt = s.get('text', '')
                                    dist = s.get('distance', 0)
                                    sim = max(0, (1 - dist) * 100)
                                    src_name = md.get('source', '未知')
                                    pg = md.get('page', 'N/A')

                                    with st.expander(f"📄 {src_name[:30]}{'...' if len(src_name)>30 else ''}", expanded=i==0):
                                        st.write(f"页码: {pg} | 相似度: {sim:.1f}%")
                                        st.text(txt[:400] + ("..." if len(txt)>400 else ""))

                            if data.get('trace_id'):
                                st.caption(f"轨迹ID: `{data['trace_id']}`")
                except Exception as e:
                    st.error(str(e))
        else:
            st.warning("请输入问题")

# ==================== 系统监控 ====================
with tab3:
    st.header("📊 系统监控")

    if st.button("🔄 刷新", key="ref_m"):
        st.rerun()

    try:
        r = requests.get(f"{st.session_state.api_base_url}/metrics", timeout=3)
        if r.status_code == 200:
            m = r.json().get("data", {})
            c1, c2, c3, c4 = st.columns(4)
            c1.metric("总轨迹", m.get("total_traces", 0))
            c1.metric("成功", m.get("successful_traces", 0))
            c2.metric("失败", m.get("failed_traces", 0))
            c2.metric("平均耗时", f"{m.get('avg_duration', 0):.2f}s")
            tot = max(m.get('total_traces', 1), 1)
            c3.metric("成功率", f"{m.get('successful_traces',0)/tot*100:.1f}%")
            c3.metric("失败率", f"{m.get('failed_traces',0)/tot*100:.1f}%")
            ts = m.get('timestamp', '')
            c4.metric("快照时间", ts[:16] if ts else "-")
    except Exception as e:
        st.error(f"获取指标失败: {e}")

    # 缓存状态
    st.subheader("💾 缓存")
    try:
        r = requests.get(f"{st.session_state.api_base_url}/cache/stats", timeout=3)
        if r.status_code == 200:
            cs = r.json().get("data", {})
            c1, c2, c3 = st.columns(3)
            c1.metric("查询缓存", f"{cs['query_cache']['size']}/{cs['query_cache']['max_size']}")
            c2.metric("向量缓存", f"{cs['vector_cache']['size']}/{cs['vector_cache']['max_size']}")
            c3.metric("嵌入缓存", f"{cs['embedding_cache']['size']}/{cs['embedding_cache']['max_size']}")
    except:
        pass

# 页脚
st.markdown("---")
st.caption("办公智能助手 - 多Agent协作文档问答系统")
