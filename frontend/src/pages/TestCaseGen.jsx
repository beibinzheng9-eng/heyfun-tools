import { useState, useEffect, useRef } from "react";
import {
  Card, Input, Button, Typography, Space, Spin, message, Empty, Tag, Modal, List, Select,
} from "antd";
import {
  ExperimentOutlined, PlusOutlined, DeleteOutlined,
  SendOutlined, CopyOutlined, FileTextOutlined,
  SaveOutlined, FolderOpenOutlined, EditOutlined,
  CheckOutlined, CheckCircleOutlined, DiffOutlined,
} from "@ant-design/icons";
import axios from "axios";

const { Title, Text } = Typography;
const { TextArea } = Input;

export default function TestCaseGen() {
  const [docUrls, setDocUrls] = useState([
    "https://o15vj1m4ie.feishu.cn/wiki/MyBownRBUiNjQMkzd2jcRonLnCe",
  ]);

  const [analyzing, setAnalyzing] = useState(false);
  const [analyzeResult, setAnalyzeResult] = useState(null);
  const [answers, setAnswers] = useState({});

  const [generating, setGenerating] = useState(false);
  const [editText, setEditText] = useState("");
  const [structuredRules, setStructuredRules] = useState("");
  const [prevText, setPrevText] = useState(""); // 上次保存的版本，用于 diff
  const [showDiff, setShowDiff] = useState(false);
  const [referenceSave, setReferenceSave] = useState(""); // 参考用例

  const [refineInput, setRefineInput] = useState("");
  const [refining, setRefining] = useState(false);
  const [chatHistory, setChatHistory] = useState([]);

  const [saveName, setSaveName] = useState("");
  const [saves, setSaves] = useState([]);
  const [showSaves, setShowSaves] = useState(false);
  const [reviewing, setReviewing] = useState(false);
  const [reviewReport, setReviewReport] = useState("");

  const composingRef = useRef(false);
  const recordLoadedRef = useRef(false);

  // 加载保存列表（用于参考选择）
  const loadSaves = async () => {
    try { const resp = await axios.get("/api/tools/testcase-gen/saves"); setSaves(resp.data.saves || []); }
    catch (e) {}
  };

  useEffect(() => {
    loadSaves();
    const params = new URLSearchParams(window.location.search);
    const recordId = params.get("record");
    if (recordId && !recordLoadedRef.current) {
      recordLoadedRef.current = true;
      axios.get(`/api/records/${recordId}`).then((res) => {
        if (!res.data.error && res.data.mindmap_text) setEditText(res.data.mindmap_text);
      }).catch(() => {});
    }
  }, []);

  const updateUrl = (i, v) => { const n = [...docUrls]; n[i] = v; setDocUrls(n); };
  const addUrl = () => setDocUrls([...docUrls, ""]);
  const removeUrl = (i) => { if (docUrls.length > 1) setDocUrls(docUrls.filter((_, j) => j !== i)); };

  const handleAnalyze = async () => {
    const urls = docUrls.map((u) => u.trim()).filter(Boolean);
    if (!urls.length) { message.warning("请输入至少一个飞书文档地址"); return; }
    setAnalyzing(true); setAnalyzeResult(null); setEditText(""); setAnswers({});
    try {
      const resp = await axios.post("/api/tools/testcase-gen/analyze", { doc_urls: urls });
      if (resp.data.error) message.error(resp.data.error);
      else {
        setAnalyzeResult(resp.data);
        if (!resp.data.questions?.length) message.success("需求描述清晰，可直接生成用例");
        else message.success(`发现 ${resp.data.questions.length} 个疑问，请确认`);
      }
    } catch (e) { message.error("分析失败: " + (e.response?.data?.detail || e.message)); }
    finally { setAnalyzing(false); }
  };

  const setAnswer = (id, value) => setAnswers({ ...answers, [id]: value });
  const allAnswered = analyzeResult?.questions?.length ? analyzeResult.questions.every((q) => answers[q.id]) : true;
  const acceptAllA = () => {
    const a = {}; (analyzeResult?.questions || []).forEach((q) => { a[q.id] = "a"; }); setAnswers(a);
  };

  const handleGenerate = async () => {
    if (!analyzeResult?._doc_content) return;
    setGenerating(true); setEditText("");
    const confirmLines = (analyzeResult?.questions || []).map((q) => {
      const ans = answers[q.id];
      if (!ans) return "";
      if (ans === "a") return `${q.question} → ${q.option_a}`;
      if (ans === "b") return `${q.question} → ${q.option_b}`;
      return `${q.question} → ${ans.replace("custom:", "")}`;
    }).filter(Boolean).join("\n");
    try {
      const resp = await axios.post("/api/tools/testcase-gen/generate", {
        doc_content: analyzeResult._doc_content,
        confirmations: confirmLines,
        reference_save: referenceSave,
      });
      if (resp.data.error) message.error(resp.data.error);
      else {
        setEditText(resp.data.mindmap_text || "");
        setStructuredRules(resp.data.structured_rules || "");
        const modules = resp.data.stats?.modules || 0;
        message.success(`用例生成完成${modules > 0 ? `（${modules} 个模块分别生成）` : ""}`);
      }
    } catch (e) { message.error("生成失败"); }
    finally { setGenerating(false); }
  };

  const handleRefine = async () => {
    if (!refineInput.trim() || !editText.trim()) return;
    const userMsg = refineInput.trim();
    setRefining(true);
    try {
      const resp = await axios.post("/api/tools/testcase-gen/refine", {
        current_content: editText, instruction: userMsg, history: chatHistory,
      });
      if (resp.data.error) { message.error(resp.data.error); }
      else if (resp.data.type === "confirm") {
        setChatHistory([...chatHistory, { role: "user", content: userMsg }, { role: "assistant", content: resp.data.question }]);
        setRefineInput("");
      } else {
        setPrevText(editText); // 保存旧版本用于 diff
        setEditText(resp.data.content); setChatHistory([]); setRefineInput("");
        message.success("修改完成");
      }
    } catch (e) { message.error("修改失败"); }
    finally { setRefining(false); }
  };

  const handleCopy = () => { if (editText) { navigator.clipboard.writeText(editText); message.success("已复制"); } };

  const handleReview = async () => {
    if (!editText.trim()) { message.warning("缺少用例内容"); return; }
    if (!analyzeResult?._doc_content && !structuredRules) { message.warning("缺少需求内容"); return; }
    setReviewing(true); setReviewReport("");
    try {
      const resp = await axios.post("/api/tools/testcase-gen/review", {
        doc_content: analyzeResult?._doc_content || "",
        structured_rules: structuredRules,
        testcases: editText,
      });
      if (resp.data.error) message.error(resp.data.error);
      else { setReviewReport(resp.data.report); message.success("核对完成"); }
    } catch (e) { message.error("核对失败"); }
    finally { setReviewing(false); }
  };
  const handleSave = async () => {
    if (!editText.trim()) return;
    const name = saveName.trim() || new Date().toLocaleString("zh-CN").replace(/[/:]/g, "-");
    try {
      const resp = await axios.post("/api/tools/testcase-gen/saves", { name, content: editText });
      if (resp.data.ok) {
        message.success(`已保存: ${resp.data.name}`);
        setSaveName(""); setPrevText(editText);
        loadSaves(); // 刷新列表
      }
    } catch (e) { message.error("保存失败"); }
  };
  const handleOpenSaves = async () => { await loadSaves(); setShowSaves(true); };
  const handleLoadSave = async (name) => {
    try {
      const resp = await axios.get(`/api/tools/testcase-gen/saves/${name}`);
      if (resp.data.content) { setPrevText(editText); setEditText(resp.data.content); setShowSaves(false); message.success(`已加载: ${name}`); }
    } catch (e) { message.error("加载失败"); }
  };
  const handleDeleteSave = async (name) => {
    try { await axios.delete(`/api/tools/testcase-gen/saves/${name}`); setSaves(saves.filter((s) => s.name !== name)); loadSaves(); }
    catch (e) { message.error("删除失败"); }
  };

  // Diff 计算
  const diffLines = showDiff && prevText ? computeDiff(prevText, editText) : null;

  const questions = analyzeResult?.questions || [];

  return (
    <div style={{ maxWidth: 1100, margin: "0 auto" }}>
      <Title level={3} style={{ marginBottom: 24 }}>
        <ExperimentOutlined style={{ marginRight: 8 }} />AI 测试分析
      </Title>

      {/* 输入文档 */}
      <Card title="飞书需求文档" style={{ marginBottom: 16, borderRadius: 12 }}>
        <div style={{ display: "flex", flexDirection: "column", gap: 12 }}>
          {docUrls.map((url, i) => (
            <div key={i} style={{ display: "flex", gap: 8, alignItems: "center" }}>
              <Tag color="blue" style={{ margin: 0, flexShrink: 0 }}>文档 {i + 1}</Tag>
              <Input placeholder="https://xxx.feishu.cn/wiki/xxx" value={url} onChange={(e) => updateUrl(i, e.target.value)} style={{ flex: 1 }} />
              {docUrls.length > 1 && <Button type="text" danger icon={<DeleteOutlined />} onClick={() => removeUrl(i)} />}
            </div>
          ))}
          <Button type="dashed" icon={<PlusOutlined />} onClick={addUrl} style={{ width: 160 }}>添加文档</Button>
        </div>
      </Card>

      <div style={{ marginBottom: 16, display: "flex", gap: 12, flexWrap: "wrap", alignItems: "center" }}>
        <Button type="primary" size="large" icon={<SendOutlined />} loading={analyzing} onClick={handleAnalyze} style={{ minWidth: 160 }}>
          {analyzing ? "分析中..." : "① 分析需求"}
        </Button>
        <Button size="large" icon={<FolderOpenOutlined />} onClick={handleOpenSaves}>历史记录</Button>
        {saves.length > 0 && (
          <div style={{ display: "flex", alignItems: "center", gap: 6 }}>
            <Text type="secondary" style={{ fontSize: 13 }}>参考用例：</Text>
            <Select
              allowClear placeholder="选择历史用例作为风格参考"
              value={referenceSave || undefined}
              onChange={(v) => setReferenceSave(v || "")}
              options={saves.map((s) => ({ value: s.name, label: s.name }))}
              style={{ width: 220 }}
            />
          </div>
        )}
      </div>

      {analyzing && (
        <Card style={{ textAlign: "center", padding: 40, borderRadius: 12 }}>
          <Spin size="large" />
          <div style={{ marginTop: 16 }}><Text type="secondary">AI 正在读取文档并分析需求疑问...</Text></div>
        </Card>
      )}

      {/* 疑问确认 */}
      {analyzeResult && !analyzing && !editText && (
        <>
          {questions.length > 0 ? (
            <Card
              title={<Space><FileTextOutlined /><span>AI 需求疑问</span><Tag color="orange">{Object.keys(answers).length}/{questions.length} 已确认</Tag></Space>}
              style={{ marginBottom: 16, borderRadius: 12 }}
            >
              <div style={{ display: "flex", flexDirection: "column", gap: 16 }}>
                {questions.map((q) => (
                  <div key={q.id} style={{
                    padding: 20, borderRadius: 12, border: answers[q.id] ? "2px solid #52c41a" : "1px solid #e8e8e8",
                    background: answers[q.id] ? "#f6ffed" : "#fafafa",
                    transition: "all 0.2s",
                  }}>
                    <div style={{ marginBottom: 14, fontWeight: 600, fontSize: 14, lineHeight: 1.6, color: "#333" }}>
                      {answers[q.id] && <CheckCircleOutlined style={{ color: "#52c41a", marginRight: 6 }} />}
                      <Tag color="blue" style={{ marginRight: 8 }}>{q.id}</Tag>
                      {q.question}
                    </div>
                    <div style={{ display: "flex", flexDirection: "column", gap: 10 }}>
                      <div
                        onClick={() => setAnswer(q.id, answers[q.id] === "a" ? undefined : "a")}
                        style={{
                          padding: "12px 16px", borderRadius: 8, cursor: "pointer", lineHeight: 1.6, fontSize: 13,
                          border: answers[q.id] === "a" ? "2px solid #1677ff" : "1px solid #d9d9d9",
                          background: answers[q.id] === "a" ? "#e6f4ff" : "#fff",
                          transition: "all 0.2s",
                        }}
                      >
                        <Tag color={answers[q.id] === "a" ? "blue" : "default"} style={{ marginRight: 8 }}>A</Tag>
                        {q.option_a}
                      </div>
                      <div
                        onClick={() => setAnswer(q.id, answers[q.id] === "b" ? undefined : "b")}
                        style={{
                          padding: "12px 16px", borderRadius: 8, cursor: "pointer", lineHeight: 1.6, fontSize: 13,
                          border: answers[q.id] === "b" ? "2px solid #1677ff" : "1px solid #d9d9d9",
                          background: answers[q.id] === "b" ? "#e6f4ff" : "#fff",
                          transition: "all 0.2s",
                        }}
                      >
                        <Tag color={answers[q.id] === "b" ? "blue" : "default"} style={{ marginRight: 8 }}>B</Tag>
                        {q.option_b}
                      </div>
                    </div>
                    <div style={{ display: "flex", gap: 8, marginTop: 12, alignItems: "center" }}>
                      <Input
                        placeholder="A/B 都不对？输入你的理解，按回车确认"
                        id={`custom-input-${q.id}`}
                        onPressEnter={(e) => { if (e.target.value.trim()) { setAnswer(q.id, `custom:${e.target.value.trim()}`); e.target.value = ""; } }}
                        style={{ flex: 1, borderRadius: 8 }}
                        suffix={<Text type="secondary" style={{ fontSize: 11 }}>Enter ↵</Text>}
                      />
                    </div>
                    {answers[q.id]?.startsWith("custom:") && (
                      <div
                        style={{
                          marginTop: 10, padding: "12px 16px", borderRadius: 8, lineHeight: 1.6, fontSize: 13,
                          border: "2px solid #52c41a", background: "#f6ffed",
                        }}
                      >
                        <Tag color="green" style={{ marginRight: 8 }}>自定义</Tag>
                        {answers[q.id].replace("custom:", "")}
                      </div>
                    )}
                  </div>
                ))}
              </div>
            </Card>
          ) : (
            <Card style={{ marginBottom: 16, borderRadius: 12, textAlign: "center", padding: 20 }}>
              <CheckCircleOutlined style={{ fontSize: 32, color: "#52c41a" }} />
              <div style={{ marginTop: 8, fontSize: 16, fontWeight: 600 }}>需求描述清晰，无疑问</div>
            </Card>
          )}

          <div style={{ marginBottom: 16 }}>
            <Button type="primary" size="large" icon={<CheckOutlined />} loading={generating} onClick={handleGenerate} style={{ minWidth: 220 }}>
              {generating ? "生成中..." : "② 生成用例"}
            </Button>
          </div>

          {generating && (
            <Card style={{ textAlign: "center", padding: 40, borderRadius: 12 }}>
              <Spin size="large" />
              <div style={{ marginTop: 16 }}><Text type="secondary">AI 正在预处理需求并按模块生成用例...</Text></div>
            </Card>
          )}
        </>
      )}

      {/* 用例编辑 */}
      {editText && !generating && (
        <Card
          title={<Space><FileTextOutlined /><span>测试用例</span><Text type="secondary" style={{ fontSize: 12, fontWeight: 400 }}>（可直接编辑）</Text></Space>}
          style={{ marginBottom: 16, borderRadius: 12 }}
          extra={<Button icon={<CopyOutlined />} onClick={handleCopy}>复制</Button>}
        >
          <TextArea
            value={editText} onChange={(e) => setEditText(e.target.value)}
            autoSize={{ minRows: 10, maxRows: 30 }}
            style={{ fontSize: 14, lineHeight: 1.8, fontFamily: "-apple-system, BlinkMacSystemFont, 'Segoe UI', Roboto, sans-serif", border: "1px solid #f0f0f0", borderRadius: 8, padding: 16 }}
          />
          <div style={{ marginTop: 12, display: "flex", gap: 8, alignItems: "center" }}>
            <Input placeholder="保存名称（可选）" value={saveName} onChange={(e) => setSaveName(e.target.value)} onPressEnter={handleSave} style={{ width: 240 }} />
            <Button type="primary" icon={<SaveOutlined />} onClick={handleSave}>保存</Button>
            <Button loading={reviewing} onClick={handleReview} icon={<CheckCircleOutlined />} style={{ marginLeft: "auto" }}>
              {reviewing ? "核对中..." : "AI 核对"}
            </Button>
          </div>

          {/* AI 核对报告 */}
          {reviewReport && (
            <Card
              size="small"
              title={reviewReport.includes("✅") ? "✅ 核对结果" : "⚠️ 核对结果"}
              style={{
                marginTop: 16, borderRadius: 10,
                borderLeft: reviewReport.includes("✅") ? "3px solid #52c41a" : "3px solid #fa8c16",
              }}
            >
              <div
                style={{ fontSize: 14, lineHeight: 2 }}
                dangerouslySetInnerHTML={{ __html: reviewMarkdown(reviewReport) }}
                onClick={(e) => {
                  const link = e.target.closest(".review-case-link");
                  if (!link) return;
                  const caseText = link.getAttribute("data-case");
                  if (!caseText || !editText) return;
                  // 在用例文本中查找并选中
                  const textarea = document.querySelector("textarea");
                  if (!textarea) return;
                  const idx = editText.indexOf(caseText.trim());
                  if (idx === -1) { message.info("未找到对应用例"); return; }
                  textarea.focus();
                  textarea.setSelectionRange(idx, idx + caseText.trim().length);
                  // 滚动到对应位置
                  const lines = editText.substring(0, idx).split("\n").length;
                  textarea.scrollTop = Math.max(0, (lines - 3) * 25);
                }}
              />
            </Card>
          )}
        </Card>
      )}

      {/* 空状态 */}
      {!analyzeResult && !editText && !analyzing && (
        <Card style={{ textAlign: "center", padding: 40, borderRadius: 12 }}>
          <Empty description={<span>输入飞书文档地址，点击「分析需求」<br /><Text type="secondary" style={{ fontSize: 12 }}>① 分析疑问 → ② 点选确认 → ③ 按模块生成用例</Text></span>} />
        </Card>
      )}

      <Modal title="历史记录" open={showSaves} onCancel={() => setShowSaves(false)} footer={null} width={500}>
        {saves.length === 0 ? <Empty description="暂无" /> : (
          <List dataSource={saves} renderItem={(item) => (
            <List.Item actions={[<Button type="link" onClick={() => handleLoadSave(item.name)}>加载</Button>, <Button type="link" danger onClick={() => handleDeleteSave(item.name)}>删除</Button>]}>
              <List.Item.Meta title={item.name} description={`${item.modified}  ·  ${(item.size / 1024).toFixed(1)} KB`} />
            </List.Item>
          )} />
        )}
      </Modal>
    </div>
  );
}

/* ---- Diff 计算 ---- */
function computeDiff(oldText, newText) {
  const oldLines = oldText.split("\n");
  const newLines = newText.split("\n");
  const result = [];
  const oldSet = new Set(oldLines);
  const newSet = new Set(newLines);

  // 简单行级 diff
  let oi = 0, ni = 0;
  while (oi < oldLines.length || ni < newLines.length) {
    if (oi < oldLines.length && ni < newLines.length && oldLines[oi] === newLines[ni]) {
      result.push({ type: "same", text: oldLines[oi] });
      oi++; ni++;
    } else if (ni < newLines.length && !oldSet.has(newLines[ni])) {
      result.push({ type: "add", text: newLines[ni] });
      ni++;
    } else if (oi < oldLines.length && !newSet.has(oldLines[oi])) {
      result.push({ type: "del", text: oldLines[oi] });
      oi++;
    } else {
      if (oi < oldLines.length) { result.push({ type: "del", text: oldLines[oi] }); oi++; }
      if (ni < newLines.length) { result.push({ type: "add", text: newLines[ni] }); ni++; }
    }
  }
  return result;
}

function chatMarkdown(md) {
  return md
    .replace(/```(\w*)\n([\s\S]*?)```/g, '<pre style="background:#e8e8e8;padding:8px;border-radius:6px;font-size:12px;margin:6px 0"><code>$2</code></pre>')
    .replace(/###\s+(.+)/g, '<div style="font-weight:700;font-size:14px;margin:10px 0 4px">$1</div>')
    .replace(/##\s+(.+)/g, '<div style="font-weight:700;font-size:15px;margin:12px 0 6px;border-bottom:1px solid #ddd;padding-bottom:4px">$1</div>')
    .replace(/\*\*(.+?)\*\*/g, '<strong>$1</strong>')
    .replace(/`([^`]+)`/g, '<code style="background:#e0e0e0;padding:1px 4px;border-radius:3px;font-size:12px">$1</code>')
    .replace(/^\d+\.\s+(.+)$/gm, '<div style="margin:3px 0;padding-left:16px">• $1</div>')
    .replace(/^[-*]\s+(.+)$/gm, '<div style="margin:3px 0;padding-left:16px">• $1</div>')
    .replace(/\n\n/g, '<div style="height:8px"></div>')
    .replace(/\n/g, '<br/>');
}


function reviewMarkdown(md) {
  let html = md
    .replace(/^⚠️(.+)$/gm, '<div style="font-weight:700;font-size:15px;margin:20px 0 10px;color:#fa8c16">⚠️$1</div>')
    .replace(/^❌(.+)$/gm, '<div style="font-weight:700;font-size:15px;margin:20px 0 10px;color:#f5222d">❌$1</div>')
    .replace(/^✅(.+)$/gm, '<div style="font-weight:700;font-size:16px;color:#52c41a;text-align:center;padding:20px 0">✅$1</div>');

  // 处理每条问题项
  html = html.replace(/^- (.+)$/gm, (match, content) => {
    // 拆分用例、需求搜索、问题
    let result = '<div style="padding:12px 16px;margin:8px 0;background:#fffbe6;border-radius:8px;border:1px solid #ffe58f">';

    // 提取 [用例]...[/用例]
    const caseMatch = content.match(/\[用例\](.+?)\[\/用例\]/);
    if (caseMatch) {
      result += `<div style="margin-bottom:8px"><span style="color:#999;font-size:12px">📍 用例：</span><br/><a class="review-case-link" data-case="${caseMatch[1]}" href="#" onclick="return false" style="color:#1677ff;cursor:pointer;font-size:13px">${caseMatch[1]}</a></div>`;
      content = content.replace(/\[用例\].+?\[\/用例\]\s*→?\s*/, '');
    }

    // 提取需求搜索
    const reqMatch = content.match(/需求搜索[：:]\s*「(.+?)」/);
    if (reqMatch) {
      result += `<div style="margin-bottom:8px"><span style="color:#999;font-size:12px">🔍 需求搜索：</span><br/><code style="background:#e6f4ff;padding:3px 8px;border-radius:4px;font-size:13px;color:#1677ff;user-select:all">${reqMatch[1]}</code></div>`;
      content = content.replace(/需求搜索[：:]\s*「.+?」\s*→?\s*/, '');
    }

    // 剩余部分作为问题描述
    const problem = content.replace(/^→?\s*问题[：:]\s*/, '').replace(/^→?\s*/, '').trim();
    if (problem) {
      result += `<div><span style="color:#999;font-size:12px">💬 问题：</span><br/><span style="font-size:13px;color:#333">${problem}</span></div>`;
    }

    result += '</div>';
    return result;
  });

  html = html.replace(/「(.+?)」/g, '<code style="background:#e6f4ff;padding:2px 6px;border-radius:4px;font-size:13px;color:#1677ff;user-select:all">$1</code>');
  html = html.replace(/\n/g, "");
  return html;
}
