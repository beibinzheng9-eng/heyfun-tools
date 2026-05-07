import { useState } from "react";
import { Card, Input, Button, Typography, Space, Spin, message, Empty, Tag } from "antd";
import { ReadOutlined, PlusOutlined, DeleteOutlined, SendOutlined, CopyOutlined } from "@ant-design/icons";
import axios from "axios";

const { Title, Text } = Typography;

export default function ReqAnalysis() {
  const [docUrls, setDocUrls] = useState([""]);
  const [loading, setLoading] = useState(false);
  const [result, setResult] = useState(null);

  const updateUrl = (i, v) => { const n = [...docUrls]; n[i] = v; setDocUrls(n); };
  const addUrl = () => setDocUrls([...docUrls, ""]);
  const removeUrl = (i) => { if (docUrls.length > 1) setDocUrls(docUrls.filter((_, j) => j !== i)); };

  const handleAnalyze = async () => {
    const urls = docUrls.map((u) => u.trim()).filter(Boolean);
    if (!urls.length) { message.warning("请输入至少一个飞书文档地址"); return; }
    setLoading(true); setResult(null);
    try {
      const resp = await axios.post("/api/tools/req-analysis", { doc_urls: urls });
      if (resp.data.error) message.error(resp.data.error);
      else { setResult(resp.data); message.success("梳理完成"); }
    } catch (e) { message.error("梳理失败: " + (e.response?.data?.detail || e.message)); }
    finally { setLoading(false); }
  };

  const handleCopy = () => {
    if (!result?.analysis) return;
    navigator.clipboard.writeText(result.analysis);
    message.success("已复制");
  };

  return (
    <div style={{ maxWidth: 1000, margin: "0 auto" }}>
      <Title level={3} style={{ marginBottom: 24 }}>
        <ReadOutlined style={{ marginRight: 8 }} />需求梳理
      </Title>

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

      <div style={{ marginBottom: 16 }}>
        <Button type="primary" size="large" icon={<SendOutlined />} loading={loading} onClick={handleAnalyze} style={{ minWidth: 160 }}>
          {loading ? "梳理中..." : "开始梳理"}
        </Button>
      </div>

      {loading && (
        <Card style={{ textAlign: "center", padding: 40, borderRadius: 12 }}>
          <Spin size="large" />
          <div style={{ marginTop: 16 }}><Text type="secondary">AI 正在读取文档并梳理需求...</Text></div>
        </Card>
      )}

      {result && !loading && (
        <Card
          title={
            <Space>
              <ReadOutlined />
              <span>需求梳理结果</span>
              {result.docs && (
                <Text type="secondary" style={{ fontWeight: 400, fontSize: 13 }}>
                  （共读取 {result.docs.length} 个文档，{result.total_chars?.toLocaleString()} 字）
                </Text>
              )}
            </Space>
          }
          style={{ borderRadius: 12 }}
          extra={<Button icon={<CopyOutlined />} onClick={handleCopy}>复制</Button>}
        >
          <div
            style={{ lineHeight: 1.8, fontSize: 14 }}
            dangerouslySetInnerHTML={{ __html: renderMarkdown(result.analysis || "") }}
          />
        </Card>
      )}

      {!result && !loading && (
        <Card style={{ textAlign: "center", padding: 40, borderRadius: 12 }}>
          <Empty description={<span>输入飞书文档地址，点击「开始梳理」<br /><Text type="secondary" style={{ fontSize: 12 }}>AI 帮你快速理解需求主流程和核心逻辑</Text></span>} />
        </Card>
      )}
    </div>
  );
}

function renderMarkdown(md) {
  const lines = md.split("\n");
  const processed = [];
  let i = 0;
  while (i < lines.length) {
    if (i + 1 < lines.length && lines[i].includes("|") && /^\s*\|[\s:|-]+\|\s*$/.test(lines[i + 1])) {
      const headers = lines[i].split("|").map((s) => s.trim()).filter(Boolean);
      i += 2;
      const rows = [];
      while (i < lines.length && lines[i].includes("|") && !/^\s*$/.test(lines[i])) {
        rows.push(lines[i].split("|").map((s) => s.trim()).filter(Boolean));
        i++;
      }
      let table = '<table style="width:100%;border-collapse:collapse;margin:12px 0;font-size:14px"><thead><tr>';
      for (const h of headers) table += `<th style="border:1px solid #e8e8e8;padding:10px 14px;background:#fafafa;font-weight:600;text-align:left">${h}</th>`;
      table += "</tr></thead><tbody>";
      for (const row of rows) { table += "<tr>"; for (let j = 0; j < headers.length; j++) table += `<td style="border:1px solid #e8e8e8;padding:8px 14px">${row[j] || ""}</td>`; table += "</tr>"; }
      table += "</tbody></table>";
      processed.push(table);
    } else { processed.push(lines[i]); i++; }
  }
  return processed.join("\n")
    .replace(/```(\w*)\n([\s\S]*?)```/g, '<pre style="background:#f6f8fa;padding:16px;border-radius:8px;overflow-x:auto;font-size:13px;margin:12px 0"><code>$2</code></pre>')
    .replace(/^---+$/gm, '<hr style="border:none;border-top:1px solid #e8e8e8;margin:20px 0"/>')
    .replace(/^##### (.+)$/gm, '<h5 style="margin:14px 0 6px;font-size:14px;font-weight:600">$1</h5>')
    .replace(/^#### (.+)$/gm, '<h4 style="margin:16px 0 8px;font-size:15px;font-weight:600">$1</h4>')
    .replace(/^### (.+)$/gm, '<h3 style="margin:20px 0 10px;font-size:16px;font-weight:600;color:#1677ff">$1</h3>')
    .replace(/^## (.+)$/gm, '<h2 style="margin:28px 0 14px;font-size:18px;font-weight:700;border-bottom:2px solid #1677ff;padding-bottom:8px;color:#222">$1</h2>')
    .replace(/^# (.+)$/gm, '<h1 style="margin:28px 0 14px;font-size:22px;font-weight:700">$1</h1>')
    .replace(/`([^`]+)`/g, '<code style="background:#f0f0f0;padding:2px 6px;border-radius:4px;font-size:13px;color:#d4380d">$1</code>')
    .replace(/\*\*(.+?)\*\*/g, '<strong>$1</strong>')
    .replace(/\*(.+?)\*/g, '<em>$1</em>')
    .replace(/^\d+\.\s+(.+)$/gm, '<li style="margin:4px 0;line-height:1.7">$1</li>')
    .replace(/^- (.+)$/gm, '<li style="margin:4px 0;line-height:1.7">$1</li>')
    .replace(/((?:<li[^>]*>.*?<\/li>(?:<br\/?>)?)+)/g, (match) => `<ul style="padding-left:22px;margin:8px 0">${match.replace(/<br\/?>/g, "")}</ul>`)
    .replace(/\n\n/g, '</p><p style="margin:10px 0">')
    .replace(/\n/g, '<br/>');
}
