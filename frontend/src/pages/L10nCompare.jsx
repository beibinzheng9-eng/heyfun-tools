import { useState, useEffect, useMemo } from "react";
import {
  Card, Table, Typography, Input, Button, message, Tabs, Tag,
  Statistic, Row, Col, Progress, Tooltip, Segmented, Select,
} from "antd";
import {
  DiffOutlined, CheckCircleOutlined, CloseCircleOutlined,
  PlusCircleOutlined, MinusCircleOutlined, SearchOutlined,
  AndroidOutlined, AppleOutlined, FileTextOutlined,
} from "@ant-design/icons";
import axios from "axios";

const { Title } = Typography;

/* ---- 字符级 diff 高亮 ---- */

function diffHighlight(str1, str2) {
  /**
   * 对比两个字符串，返回 [segments1, segments2]
   * 每个 segment = { text, type: 'same' | 'diff' }
   * 使用最长公共子序列（LCS）算法找出相同部分
   */
  if (!str1 && !str2) return [[], []];
  if (!str1) return [[], [{ text: str2, type: "diff" }]];
  if (!str2) return [[{ text: str1, type: "diff" }], []];
  if (str1 === str2) return [[{ text: str1, type: "same" }], [{ text: str2, type: "same" }]];

  // LCS 表
  const m = str1.length, n = str2.length;
  const dp = Array.from({ length: m + 1 }, () => new Uint16Array(n + 1));
  for (let i = 1; i <= m; i++) {
    for (let j = 1; j <= n; j++) {
      dp[i][j] = str1[i - 1] === str2[j - 1] ? dp[i - 1][j - 1] + 1 : Math.max(dp[i - 1][j], dp[i][j - 1]);
    }
  }

  // 回溯得到 diff
  const ops = [];
  let i = m, j = n;
  while (i > 0 || j > 0) {
    if (i > 0 && j > 0 && str1[i - 1] === str2[j - 1]) {
      ops.push({ type: "same", c1: str1[i - 1], c2: str2[j - 1] });
      i--; j--;
    } else if (j > 0 && (i === 0 || dp[i][j - 1] >= dp[i - 1][j])) {
      ops.push({ type: "add", c2: str2[j - 1] });
      j--;
    } else {
      ops.push({ type: "del", c1: str1[i - 1] });
      i--;
    }
  }
  ops.reverse();

  // 合并连续相同类型
  const segs1 = [], segs2 = [];
  for (const op of ops) {
    if (op.type === "same") {
      if (segs1.length && segs1[segs1.length - 1].type === "same") segs1[segs1.length - 1].text += op.c1;
      else segs1.push({ text: op.c1, type: "same" });
      if (segs2.length && segs2[segs2.length - 1].type === "same") segs2[segs2.length - 1].text += op.c2;
      else segs2.push({ text: op.c2, type: "same" });
    } else if (op.type === "del") {
      if (segs1.length && segs1[segs1.length - 1].type === "diff") segs1[segs1.length - 1].text += op.c1;
      else segs1.push({ text: op.c1, type: "diff" });
    } else {
      if (segs2.length && segs2[segs2.length - 1].type === "diff") segs2[segs2.length - 1].text += op.c2;
      else segs2.push({ text: op.c2, type: "diff" });
    }
  }
  return [segs1, segs2];
}

function DiffText({ segments }) {
  if (!segments || segments.length === 0) return <span style={{ color: "#ccc", fontStyle: "italic" }}>(空)</span>;
  return (
    <span>
      {segments.map((seg, i) =>
        seg.type === "diff" ? (
          <span key={i} style={{ background: "#e6f4ff", color: "#1677ff", padding: "1px 2px", borderRadius: 2, fontWeight: 600 }}>{seg.text}</span>
        ) : (
          <span key={i}>{seg.text}</span>
        )
      )}
    </span>
  );
}

function renderDiffCell(myValue, otherValue, isMismatch) {
  if (!isMismatch) {
    if (!myValue) return <span style={{ color: "#ccc", fontStyle: "italic" }}>(空)</span>;
    return <Tooltip title={myValue}><span>{myValue}</span></Tooltip>;
  }
  const [mySegs] = diffHighlight(myValue || "", otherValue || "");
  return <Tooltip title={myValue}><DiffText segments={mySegs} /></Tooltip>;
}

/* ---- 飞书工作表选择器（标注不一致数量） ---- */

function SheetSelector({ sheetNames, activeSheet, onChange, bySheet }) {
  if (!sheetNames || sheetNames.length === 0) return null;

  // 计算每个 sheet 的不一致总数（en + ar 的 mismatch）
  const getMismatchCount = (sheetTitle) => {
    if (!bySheet) return 0;
    const sheet = bySheet.find((s) => s.title === sheetTitle);
    if (!sheet) return 0;
    return (sheet.en?.stats?.mismatch || 0) + (sheet.ar?.stats?.mismatch || 0);
  };

  // 计算全部的不一致总数
  const totalMismatch = sheetNames.reduce((sum, name) => sum + getMismatchCount(name), 0);

  const options = [
    {
      value: "__all__",
      label: (
        <span style={{ display: "flex", alignItems: "center", gap: 8 }}>
          <span>{`全部 (${sheetNames.length} 个工作表)`}</span>
          {totalMismatch > 0 && (
            <Tag color="error" style={{ margin: 0, borderRadius: 10, fontSize: 12, lineHeight: "18px", padding: "0 6px" }}>
              {totalMismatch} 不一致
            </Tag>
          )}
        </span>
      ),
    },
    ...sheetNames.map((name) => {
      const mismatch = getMismatchCount(name);
      return {
        value: name,
        label: (
          <span style={{ display: "flex", alignItems: "center", gap: 8 }}>
            <span>{name}</span>
            {mismatch > 0 ? (
              <Tag color="error" style={{ margin: 0, borderRadius: 10, fontSize: 12, lineHeight: "18px", padding: "0 6px" }}>
                {mismatch} 不一致
              </Tag>
            ) : (
              <CheckCircleOutlined style={{ color: "#52c41a", fontSize: 14 }} />
            )}
          </span>
        ),
      };
    }),
  ];

  return (
    <div style={{ marginBottom: 16, display: "flex", alignItems: "center", gap: 12 }}>
      <FileTextOutlined style={{ fontSize: 16, color: "#999" }} />
      <span style={{ fontWeight: 500, whiteSpace: "nowrap" }}>飞书工作表：</span>
      <Select
        value={activeSheet}
        onChange={onChange}
        options={options}
        style={{ minWidth: 300 }}
        placeholder="选择工作表"
      />
    </div>
  );
}

/* ---- 获取当前选中 sheet 的数据 ---- */

function getSheetData(data, activeSheet, langKey) {
  if (!data) return null;
  if (activeSheet === "__all__") {
    return data[langKey];
  }
  // 从 by_sheet 中找到对应 tab
  const sheet = data.by_sheet?.find((s) => s.title === activeSheet);
  return sheet?.[langKey] || null;
}

/* ---- Android 端（翻译接口 vs 飞书） ---- */

const ANDROID_STATUS_MAP = {
  match: { color: "success", icon: <CheckCircleOutlined />, label: "一致" },
  mismatch: { color: "error", icon: <CloseCircleOutlined />, label: "不一致" },
  feishu_only: { color: "warning", icon: <PlusCircleOutlined />, label: "仅飞书" },
  both_empty: { color: "default", icon: <MinusCircleOutlined />, label: "双方为空" },
};

function AndroidPanel({ appId, appSecret, docUrl, initialData }) {
  const [loading, setLoading] = useState(false);
  const [progress, setProgress] = useState(0);
  const [data, setData] = useState(null);
  const [activeSheet, setActiveSheet] = useState("__all__");
  const [activeLang, setActiveLang] = useState("en");
  const [activeFilter, setActiveFilter] = useState("all");
  const [searchText, setSearchText] = useState("");

  useEffect(() => { if (initialData) setData(initialData); }, [initialData]);

  const handleCompare = async () => {
    if (!docUrl) { message.warning("请输入飞书表格地址"); return; }
    setLoading(true);
    setData(null);
    setActiveSheet("__all__");
    setProgress(10);
    const timer = setInterval(() => setProgress((p) => (p >= 90 ? 90 : p + 3)), 500);
    try {
      const res = await axios.post("/api/tools/translation-api-compare", {
        app_id: appId, app_secret: appSecret, doc_url: docUrl,
      });
      if (res.data.error) { message.error(res.data.error); }
      else { setData(res.data); message.success("校对完成"); }
    } catch (e) {
      message.error("请求失败: " + (e.response?.data?.detail || e.message));
    }
    clearInterval(timer);
    setProgress(100);
    setTimeout(() => { setLoading(false); setProgress(0); }, 500);
  };

  const langData = getSheetData(data, activeSheet, activeLang);
  const stats = langData?.stats || {};

  const filtered = useMemo(() => {
    let list = langData?.results || [];
    if (activeFilter !== "all") {
      list = list.filter((r) => r.status === activeFilter);
    }
    if (searchText) {
      const q = searchText.toLowerCase();
      list = list.filter((r) =>
        r.key.toLowerCase().includes(q) ||
        (r.api || "").toLowerCase().includes(q) ||
        (r.feishu || "").toLowerCase().includes(q)
      );
    }
    return list;
  }, [langData, activeFilter, searchText]);

  const columns = [
    { title: "#", width: 60, align: "center", render: (_, __, i) => i + 1 },
    { title: "Key", dataIndex: "key", width: 280, ellipsis: true, sorter: (a, b) => a.key.localeCompare(b.key) },
    { title: "飞书值", dataIndex: "feishu", ellipsis: true, render: (v, r) => renderDiffCell(v, r.api, r.status === "mismatch") },
    { title: "Android 客户端值", dataIndex: "api", ellipsis: true, render: (v, r) => renderDiffCell(v, r.feishu, r.status === "mismatch") },
    {
      title: "状态", dataIndex: "status", width: 100, align: "center",
      render: (s) => { const info = ANDROID_STATUS_MAP[s] || {}; return <Tag icon={info.icon} color={info.color}>{info.label}</Tag>; },
    },
  ];

  // 根据当前选中的 sheet 计算语言 tab 的数量
  const getEnData = () => getSheetData(data, activeSheet, "en");
  const getArData = () => getSheetData(data, activeSheet, "ar");

  const langTabs = [];
  if (data) {
    const enD = getEnData();
    const arD = getArData();
    if (enD) langTabs.push({ key: "en", label: `English (${enD.stats?.total || 0})` });
    if (arD) langTabs.push({ key: "ar", label: `Arabic (${arD.stats?.total || 0})` });
  }

  const filterTabs = [
    { key: "all", label: `全部 (${stats.total || 0})` },
    { key: "match", label: `一致 (${stats.match || 0})` },
    { key: "mismatch", label: `不一致 (${stats.mismatch || 0})` },
    { key: "feishu_only", label: `仅飞书 (${stats.feishu_only || 0})` },
    { key: "both_empty", label: `双方为空 (${stats.both_empty || 0})` },
  ];

  const sheetNames = data?.parsed_sheet_names || [];

  return (
    <>
      <Button type="primary" onClick={handleCompare} loading={loading} size="large" style={{ marginBottom: 16 }}>
        开始校对
      </Button>
      {loading && (
        <Progress percent={progress} status="active" style={{ marginBottom: 16 }}
          strokeColor={{ from: "#108ee9", to: "#87d068" }} />
      )}
      {data && (
        <>
          <SheetSelector
            sheetNames={sheetNames}
            activeSheet={activeSheet}
            onChange={(v) => { setActiveSheet(v); setActiveFilter("all"); setSearchText(""); }}
            bySheet={data?.by_sheet}
          />
          <Tabs
            activeKey={activeLang}
            onChange={(k) => { setActiveLang(k); setActiveFilter("all"); setSearchText(""); }}
            items={langTabs.length > 0 ? langTabs : [{ key: "en", label: "English" }, { key: "ar", label: "Arabic" }]}
            style={{ marginBottom: 16 }}
          />
          <div style={{ display: "flex", gap: 16, marginBottom: 24 }}>
            <Card style={{ borderRadius: 12, flex: 1, textAlign: "center" }}><Statistic title="全部" value={stats.total || 0} /></Card>
            <Card style={{ borderRadius: 12, flex: 1, textAlign: "center" }}><Statistic title="一致" value={stats.match || 0} valueStyle={{ color: "#52c41a" }} /></Card>
            <Card style={{ borderRadius: 12, flex: 1, textAlign: "center" }}><Statistic title="不一致" value={stats.mismatch || 0} valueStyle={{ color: stats.mismatch ? "#ff4d4f" : "#999" }} /></Card>
            <Card style={{ borderRadius: 12, flex: 1, textAlign: "center" }}><Statistic title="仅飞书有" value={stats.feishu_only || 0} valueStyle={{ color: stats.feishu_only ? "#faad14" : "#999" }} /></Card>
            <Card style={{ borderRadius: 12, flex: 1, textAlign: "center" }}><Statistic title="双方为空" value={stats.both_empty || 0} valueStyle={{ color: "#999" }} /></Card>
          </div>
          <Card style={{ borderRadius: 12 }} tabList={filterTabs} activeTabKey={activeFilter} onTabChange={setActiveFilter}
            extra={<Input placeholder="搜索 Key 或值" prefix={<SearchOutlined />} allowClear value={searchText} onChange={(e) => setSearchText(e.target.value)} style={{ width: 240 }} />}
          >
            <Table dataSource={filtered} columns={columns} rowKey="key"
              pagination={{ defaultPageSize: 50, showSizeChanger: true, pageSizeOptions: [20, 50, 100, 200], showTotal: (t) => `共 ${t} 条` }}
              size="middle" scroll={{ x: "max-content" }} />
          </Card>
        </>
      )}
    </>
  );
}

/* ---- iOS 端（飞书 vs 本地 Language.xlsx） ---- */

const IOS_STATUS_MAP = {
  match: { color: "success", icon: <CheckCircleOutlined />, label: "一致" },
  mismatch: { color: "error", icon: <CloseCircleOutlined />, label: "不一致" },
  feishu_only: { color: "warning", icon: <PlusCircleOutlined />, label: "仅飞书" },
  both_empty: { color: "default", icon: <MinusCircleOutlined />, label: "双方为空" },
};

function IosPanel({ appId, appSecret, docUrl, initialData }) {
  const [loading, setLoading] = useState(false);
  const [progress, setProgress] = useState(0);
  const [data, setData] = useState(null);
  const [activeSheet, setActiveSheet] = useState("__all__");
  const [activeLang, setActiveLang] = useState("en");
  const [activeFilter, setActiveFilter] = useState("all");
  const [searchText, setSearchText] = useState("");

  useEffect(() => { if (initialData) setData(initialData); }, [initialData]);

  const handleCompare = async () => {
    if (!docUrl) { message.warning("请输入飞书表格地址"); return; }
    setLoading(true);
    setData(null);
    setActiveSheet("__all__");
    setProgress(10);
    const timer = setInterval(() => setProgress((p) => (p >= 90 ? 90 : p + 3)), 500);
    try {
      const res = await axios.post("/api/tools/l10n-compare", {
        app_id: appId, app_secret: appSecret, doc_url: docUrl,
      });
      if (res.data.error) { message.error(res.data.error); }
      else { setData(res.data); message.success("校对完成"); }
    } catch (e) {
      message.error("请求失败: " + (e.response?.data?.detail || e.message));
    }
    clearInterval(timer);
    setProgress(100);
    setTimeout(() => { setLoading(false); setProgress(0); }, 500);
  };

  const langData = getSheetData(data, activeSheet, activeLang);
  const stats = langData?.stats || {};

  const filtered = useMemo(() => {
    let list = langData?.results || [];
    if (activeFilter !== "all") {
      list = list.filter((r) => r.status === activeFilter);
    }
    if (searchText) {
      const q = searchText.toLowerCase();
      list = list.filter((r) =>
        r.key.toLowerCase().includes(q) ||
        (r.feishu || "").toLowerCase().includes(q) ||
        (r.local || "").toLowerCase().includes(q)
      );
    }
    return list;
  }, [langData, activeFilter, searchText]);

  const columns = [
    { title: "#", width: 60, align: "center", render: (_, __, i) => i + 1 },
    { title: "Key", dataIndex: "key", width: 280, ellipsis: true, sorter: (a, b) => a.key.localeCompare(b.key) },
    { title: "飞书值", dataIndex: "feishu", ellipsis: true, render: (v, r) => renderDiffCell(v, r.local, r.status === "mismatch") },
    { title: "iOS 客户端值", dataIndex: "local", ellipsis: true, render: (v, r) => renderDiffCell(v, r.feishu, r.status === "mismatch") },
    {
      title: "状态", dataIndex: "status", width: 100, align: "center",
      render: (s) => { const info = IOS_STATUS_MAP[s] || {}; return <Tag icon={info.icon} color={info.color}>{info.label}</Tag>; },
    },
  ];

  const getEnData = () => getSheetData(data, activeSheet, "en");
  const getArData = () => getSheetData(data, activeSheet, "ar");

  const filterTabs = [
    { key: "all", label: `全部 (${stats.total || 0})` },
    { key: "match", label: `一致 (${stats.match || 0})` },
    { key: "mismatch", label: `不一致 (${stats.mismatch || 0})` },
    { key: "feishu_only", label: `仅飞书 (${stats.feishu_only || 0})` },
    { key: "both_empty", label: `双方为空 (${stats.both_empty || 0})` },
  ];

  const sheetNames = data?.parsed_sheet_names || [];

  return (
    <>
      <Button type="primary" onClick={handleCompare} loading={loading} size="large" style={{ marginBottom: 16 }}>
        开始校对
      </Button>
      {loading && (
        <Progress percent={progress} status="active" style={{ marginBottom: 16 }}
          strokeColor={{ from: "#108ee9", to: "#87d068" }} />
      )}
      {data && (
        <>
          <SheetSelector
            sheetNames={sheetNames}
            activeSheet={activeSheet}
            onChange={(v) => { setActiveSheet(v); setActiveFilter("all"); setSearchText(""); }}
            bySheet={data?.by_sheet}
          />
          <Tabs
            activeKey={activeLang}
            onChange={(k) => { setActiveLang(k); setActiveFilter("all"); setSearchText(""); }}
            items={[
              { key: "en", label: `English (${getEnData()?.stats?.total || 0})` },
              { key: "ar", label: `Arabic (${getArData()?.stats?.total || 0})` },
            ]}
            style={{ marginBottom: 16 }}
          />
          <div style={{ display: "flex", gap: 16, marginBottom: 24 }}>
            <Card style={{ borderRadius: 12, flex: 1, textAlign: "center" }}><Statistic title="全部" value={stats.total || 0} /></Card>
            <Card style={{ borderRadius: 12, flex: 1, textAlign: "center" }}><Statistic title="一致" value={stats.match || 0} valueStyle={{ color: "#52c41a" }} /></Card>
            <Card style={{ borderRadius: 12, flex: 1, textAlign: "center" }}><Statistic title="不一致" value={stats.mismatch || 0} valueStyle={{ color: stats.mismatch ? "#ff4d4f" : "#999" }} /></Card>
            <Card style={{ borderRadius: 12, flex: 1, textAlign: "center" }}><Statistic title="仅飞书有" value={stats.feishu_only || 0} valueStyle={{ color: stats.feishu_only ? "#faad14" : "#999" }} /></Card>
            <Card style={{ borderRadius: 12, flex: 1, textAlign: "center" }}><Statistic title="双方为空" value={stats.both_empty || 0} valueStyle={{ color: "#999" }} /></Card>
          </div>
          <Card style={{ borderRadius: 12 }} tabList={filterTabs} activeTabKey={activeFilter} onTabChange={setActiveFilter}
            extra={<Input placeholder="搜索 Key 或值" prefix={<SearchOutlined />} allowClear value={searchText} onChange={(e) => setSearchText(e.target.value)} style={{ width: 240 }} />}
          >
            <Table dataSource={filtered} columns={columns} rowKey="key"
              pagination={{ defaultPageSize: 50, showSizeChanger: true, pageSizeOptions: [20, 50, 100, 200], showTotal: (t) => `共 ${t} 条` }}
              size="middle" scroll={{ x: "max-content" }} />
          </Card>
        </>
      )}
    </>
  );
}

/* ---- 主页面 ---- */

export default function L10nCompare() {
  const [platform, setPlatform] = useState("android");
  const [docUrl, setDocUrl] = useState("https://o15vj1m4ie.feishu.cn/wiki/RXmowdhgQixJftk3amocZM22n0d?fromScene=spaceOverview&sheet=0AedKN");
  const [appId, setAppId] = useState("");
  const [appSecret, setAppSecret] = useState("");
  const [androidRecord, setAndroidRecord] = useState(null);
  const [iosRecord, setIosRecord] = useState(null);

  useEffect(() => {
    axios.get("/api/config/feishu").then((res) => {
      if (res.data.app_id) setAppId(res.data.app_id);
      if (res.data.app_secret) setAppSecret(res.data.app_secret);
    }).catch(() => {});

    // 从 URL 参数加载历史记录
    const params = new URLSearchParams(window.location.search);
    const recordId = params.get("record");
    if (recordId) {
      axios.get(`/api/records/${recordId}`).then((res) => {
        if (res.data.error) {
          message.warning({ content: "记录不存在或已过期", key: "record-load" });
          return;
        }
        const recordType = res.data._type;
        if (recordType === "android") {
          setPlatform("android");
          setAndroidRecord(res.data);
        } else if (recordType === "ios") {
          setPlatform("ios");
          setIosRecord(res.data);
        }
        message.success({ content: "已加载历史记录", key: "record-load" });
      }).catch(() => {});
    }
  }, []);

  return (
    <div style={{ maxWidth: 1200, margin: "0 auto" }}>
      <div style={{ display: "flex", alignItems: "center", justifyContent: "space-between", marginBottom: 24 }}>
        <Title level={3} style={{ margin: 0 }}><DiffOutlined /> 多语言校对</Title>
        <Segmented
          value={platform}
          onChange={setPlatform}
          options={[
            {
              value: "android",
              label: (
                <div style={{ display: "flex", alignItems: "center", gap: 6, padding: "4px 12px" }}>
                  <AndroidOutlined style={{ fontSize: 18, color: platform === "android" ? "#3ddc84" : undefined }} />
                  <span style={{ fontWeight: 600 }}>Android</span>
                </div>
              ),
            },
            {
              value: "ios",
              label: (
                <div style={{ display: "flex", alignItems: "center", gap: 6, padding: "4px 12px" }}>
                  <AppleOutlined style={{ fontSize: 18, color: platform === "ios" ? "#007aff" : undefined }} />
                  <span style={{ fontWeight: 600 }}>iOS</span>
                </div>
              ),
            },
          ]}
          size="large"
          style={{
            padding: 4,
            borderRadius: 12,
            background: "rgba(0,0,0,0.04)",
          }}
        />
      </div>

      <Card style={{ marginBottom: 24, borderRadius: 12 }}>
        <div style={{ maxWidth: 600 }}>
          <div style={{ marginBottom: 12 }}>
            <label style={{ display: "block", marginBottom: 4, fontWeight: 500 }}>飞书表格地址</label>
            <Input
              placeholder="https://xxx.feishu.cn/wiki/xxx"
              value={docUrl}
              onChange={(e) => setDocUrl(e.target.value)}
            />
          </div>
        </div>
      </Card>

      {/* 两个面板始终挂载，用 display 切换，保留各自查询状态 */}
      <div style={{ display: platform === "android" ? "block" : "none" }}>
        <AndroidPanel appId={appId} appSecret={appSecret} docUrl={docUrl} initialData={androidRecord} />
      </div>
      <div style={{ display: platform === "ios" ? "block" : "none" }}>
        <IosPanel appId={appId} appSecret={appSecret} docUrl={docUrl} initialData={iosRecord} />
      </div>
    </div>
  );
}
