import { useState, useEffect, useRef } from "react";
import {
  Upload, Card, Table, Tag, Typography, Space, Statistic,
  Row, Col, message, Progress, Tooltip, Input, Button, Tabs, Form, Switch,
} from "antd";
import {
  InboxOutlined, CheckCircleOutlined, CloseCircleOutlined,
  LinkOutlined, FileExcelOutlined, CloudOutlined,
} from "@ant-design/icons";
import axios from "axios";

const { Title } = Typography;
const { Dragger } = Upload;

export default function OssChecker() {
  const [loading, setLoading] = useState(false);
  const [data, setData] = useState(null);
  const [activeTab, setActiveTab] = useState("all");
  const [progress, setProgress] = useState(0);
  const [inputMode, setInputMode] = useState("feishu");

  // 飞书表单
  const [appId, setAppId] = useState("");
  const [appSecret, setAppSecret] = useState("");
  const [docUrl, setDocUrl] = useState("");
  const [useAi, setUseAi] = useState(false);
  const [fields, setFields] = useState("prop_icon,prop_effect");
  const [rowPrefix, setRowPrefix] = useState("v1_");

  const recordLoadedRef = useRef(false);

  useEffect(() => {
    axios.get("/api/config/feishu").then((res) => {
      if (res.data.app_id) setAppId(res.data.app_id);
      if (res.data.app_secret) setAppSecret(res.data.app_secret);
      if (res.data.doc_url) setDocUrl(res.data.doc_url);
    }).catch(() => {});

    // 从 URL 参数加载历史记录（用 ref 防止 StrictMode 重复执行）
    const params = new URLSearchParams(window.location.search);
    const recordId = params.get("record");
    if (recordId && !recordLoadedRef.current) {
      recordLoadedRef.current = true;
      axios.get(`/api/records/${recordId}`).then((res) => {
        if (!res.data.error) {
          setData(res.data);
          message.success({ content: "已加载历史记录", key: "record-load" });
        } else {
          message.warning({ content: "记录不存在或已过期", key: "record-load" });
        }
      }).catch(() => {});
    }
  }, []);

  const startProgress = () => {
    setProgress(10);
    return setInterval(() => {
      setProgress((prev) => (prev >= 90 ? 90 : prev + 3));
    }, 500);
  };

  const stopProgress = (timer) => {
    clearInterval(timer);
    setProgress(100);
    setTimeout(() => { setLoading(false); setProgress(0); }, 600);
  };

  const handleUpload = async (file) => {
    setLoading(true);
    setData(null);
    const timer = startProgress();
    const formData = new FormData();
    formData.append("file", file);
    try {
      const res = await axios.post("/api/tools/oss-checker", formData);
      if (res.data.error) { message.error(res.data.error); }
      else { setData(res.data); message.success(`检查完成，共 ${res.data.total_checked} 个资源`); }
    } catch (e) {
      message.error("请求失败: " + (e.response?.data?.detail || e.message));
    }
    stopProgress(timer);
    return false;
  };

  const handleFeishu = async () => {
    if (!appId || !appSecret || !docUrl) {
      message.warning("请填写完整的飞书配置");
      return;
    }
    setLoading(true);
    setData(null);
    const timer = startProgress();
    try {
      const res = await axios.post("/api/tools/oss-checker/feishu", {
        app_id: appId,
        app_secret: appSecret,
        doc_url: docUrl,
        use_ai: useAi,
        fields: fields.split(",").map((f) => f.trim()).filter(Boolean),
        row_prefix: rowPrefix.trim() || "v1_",
      });
      if (res.data.error) { message.error(res.data.error); }
      else { setData(res.data); message.success(`检查完成，共 ${res.data.total_checked} 个资源`); }
    } catch (e) {
      message.error("请求失败: " + (e.response?.data?.detail || e.message));
    }
    stopProgress(timer);
  };

  // 计算分组信息
  const getPrefix = (filename) => {
    return filename.replace(/_?\d+[-_]\d+\..+$/, "").replace(/_?\d+\..+$/, "");
  };

  const groupStats = {};
  if (data?.results) {
    for (const r of data.results) {
      const prefix = getPrefix(r.filename);
      if (!groupStats[prefix]) {
        groupStats[prefix] = { total: 0, uploaded: 0, missing: 0, field: r.field };
      }
      groupStats[prefix].total++;
      if (r.uploaded) groupStats[prefix].uploaded++;
      else groupStats[prefix].missing++;
    }
  }

  const groupColors = [
    "#1677ff", "#52c41a", "#722ed1", "#eb2f96", "#fa8c16",
    "#13c2c2", "#2f54eb", "#a0d911", "#f5222d", "#faad14",
  ];
  const groupColorMap = {};
  Object.keys(groupStats).forEach((prefix, i) => {
    groupColorMap[prefix] = groupColors[i % groupColors.length];
  });

  const columns = [
    {
      title: "#", width: 50, align: "center",
      render: (_, __, index) => index + 1,
    },
    {
      title: "字段", dataIndex: "field", width: 110,
      render: (v) => <Tag color={v === "prop_icon" ? "blue" : "purple"}>{v}</Tag>,
    },
    {
      title: "分组", dataIndex: "filename", width: 200,
      render: (v) => {
        const prefix = getPrefix(v);
        return <Tag color={groupColorMap[prefix]}>{prefix}</Tag>;
      },
      filters: Object.keys(groupStats).map((p) => ({ text: `${p} (${groupStats[p].total})`, value: p })),
      onFilter: (value, record) => getPrefix(record.filename) === value,
    },
    { title: "文件名", dataIndex: "filename", ellipsis: true,
      sorter: (a, b) => a.filename.localeCompare(b.filename, undefined, { numeric: true }) },
    {
      title: "完整 URL", dataIndex: "url", ellipsis: true,
      render: (v, r) => (
        <Tooltip title={v}>
          {r.uploaded ? (
            <a href={v} target="_blank" rel="noreferrer">{v}</a>
          ) : (
            <span style={{ color: "#999" }}>{v}</span>
          )}
        </Tooltip>
      ),
    },
    {
      title: "状态", dataIndex: "uploaded", width: 100, align: "center",
      render: (v) =>
        v === null ? (
          <Tag color="default">仅展示</Tag>
        ) : v ? (
          <Tag icon={<CheckCircleOutlined />} color="success">已上传</Tag>
        ) : (
          <Tag icon={<CloseCircleOutlined />} color="error">未上传</Tag>
        ),
    },
  ];

  const filteredData = data?.results?.filter((r) => {
    if (activeTab === "all") return true;
    if (activeTab === "uploaded") return r.uploaded;
    if (activeTab === "missing") return !r.uploaded;
    return r.field === activeTab;
  });

  const allFields = data ? [...new Set(data.results?.map((r) => r.field) || [])] : [];

  const tabItems = [
    { key: "all", tab: `全部 (${data?.total_checked || 0})` },
    { key: "uploaded", tab: `已上传 (${data?.results?.filter((r) => r.uploaded).length || 0})` },
    { key: "missing", tab: `未上传 (${data?.results?.filter((r) => !r.uploaded).length || 0})` },
    ...allFields.map((f) => ({
      key: f,
      tab: `${f} (${data?.results?.filter((r) => r.field === f).length || 0})`,
    })),
  ];

  const modeItems = [
    {
      key: "feishu",
      label: <span><LinkOutlined /> 飞书文档</span>,
    },
    {
      key: "excel",
      label: <span><FileExcelOutlined /> 上传 Excel</span>,
    },
  ];

  return (
    <div style={{ maxWidth: 1200, margin: "0 auto" }}>
      <Title level={3}><CloudOutlined /> OSS 资源检查</Title>

      <Card style={{ marginBottom: 24, borderRadius: 12 }}>
        <Tabs items={modeItems} activeKey={inputMode} onChange={setInputMode} />

        {inputMode === "feishu" ? (
          <div style={{ maxWidth: 600 }}>
            <Form layout="vertical">
              <Form.Item label="文档地址">
                <Input
                  placeholder="飞书文档 URL，如 https://xxx.feishu.cn/wiki/xxx"
                  value={docUrl}
                  onChange={(e) => setDocUrl(e.target.value)}
                />
              </Form.Item>
              <Form.Item label="检查字段（逗号分隔）" tooltip="填写要检查的表头字段名，支持模糊匹配">
                <Input
                  placeholder="prop_icon,prop_effect"
                  value={fields}
                  onChange={(e) => setFields(e.target.value)}
                />
              </Form.Item>
              <Form.Item label="数据行特征" tooltip="数据行包含的关键词，用于定位表格中每行数据的起始位置">
                <Input
                  placeholder="v1_"
                  value={rowPrefix}
                  onChange={(e) => setRowPrefix(e.target.value)}
                />
              </Form.Item>
              <Button type="primary" onClick={handleFeishu} loading={loading} size="large">
                开始检查
              </Button>
              <div style={{ marginTop: 12 }}>
                <Switch checked={useAi} onChange={setUseAi} />
                <span style={{ marginLeft: 8, color: "#666" }}>
                  AI 智能体 {useAi ? "(已开启)" : "(已关闭)"}
                </span>
              </div>
            </Form>
          </div>
        ) : (
          <Dragger
            accept=".xlsx,.xls"
            showUploadList={false}
            beforeUpload={handleUpload}
            disabled={loading}
          >
            <p className="ant-upload-drag-icon"><InboxOutlined /></p>
            <p className="ant-upload-text">点击或拖拽 Excel 文件到此处</p>
            <p className="ant-upload-hint">支持 .xlsx / .xls 格式</p>
          </Dragger>
        )}

        {loading && (
          <Progress
            percent={progress}
            status="active"
            style={{ marginTop: 16 }}
            strokeColor={{ from: "#108ee9", to: "#87d068" }}
          />
        )}
      </Card>

      {data && (
        <>
          <Row gutter={16} style={{ marginBottom: 24 }}>
            {allFields.map((field) => {
              const items = data.results?.filter((r) => r.field === field) || [];
              const uploaded = items.filter((r) => r.uploaded).length;
              const missing = items.filter((r) => !r.uploaded).length;
              return (
                <Col span={Math.max(6, Math.floor(24 / allFields.length))} key={field}>
                  <Card style={{ borderRadius: 12 }}>
                    <Space size="large">
                      <Statistic title={`${field} 已上传`} value={uploaded}
                        valueStyle={{ color: "#52c41a" }} suffix={`/ ${items.length}`} />
                      <Statistic title="未上传" value={missing}
                        valueStyle={{ color: missing ? "#ff4d4f" : "#999" }} />
                    </Space>
                  </Card>
                </Col>
              );
            })}
          </Row>

          <Card
            style={{ borderRadius: 12 }}
            tabList={tabItems}
            activeTabKey={activeTab}
            onTabChange={setActiveTab}
          >
            <Table
              dataSource={filteredData}
              columns={columns}
              rowKey={(r) => `${r.field}-${r.filename}`}
              pagination={{ defaultPageSize: 100, showSizeChanger: true, pageSizeOptions: [20, 50, 100], showTotal: (t) => `共 ${t} 条` }}
              size="middle"
            />
          </Card>
        </>
      )}
    </div>
  );
}
