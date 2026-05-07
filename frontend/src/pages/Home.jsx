import { useEffect, useState } from "react";
import { useNavigate } from "react-router-dom";
import { Card, Row, Col, Typography } from "antd";
import { CloudOutlined, RightOutlined, DiffOutlined, ExperimentOutlined, ApartmentOutlined, ReadOutlined } from "@ant-design/icons";
import axios from "axios";

const { Title, Text } = Typography;
const toolRoutes = {
  "oss-checker": "/oss-checker",
  "l10n-compare": "/l10n-compare",
  "testcase-gen": "/testcase-gen",
  "mermaid-chart": "/mermaid-chart",
  "req-analysis": "/req-analysis",
};

const PUBLIC_TOOLS = ["oss-checker", "l10n-compare", "testcase-gen"];

export default function Home() {
  const [tools, setTools] = useState([]);
  const navigate = useNavigate();
  const isAdmin = new URLSearchParams(window.location.search).has("admin");

  useEffect(() => {
    axios.get("/api/tools").then((res) => setTools(res.data));
  }, []);

  const visibleTools = isAdmin ? tools : tools.filter((t) => PUBLIC_TOOLS.includes(t.id));

  return (
    <div style={{ maxWidth: 960, margin: "0 auto" }}>
      <div style={{ textAlign: "center", padding: "48px 0 40px" }}>
        <img src="/logo.png" alt="HeyFun" style={{
          width: 72, height: 72, borderRadius: 18, marginBottom: 20,
          boxShadow: "0 4px 20px rgba(82,196,26,0.25)",
        }} />
        <Title level={2} style={{ marginBottom: 4 }}>HeyFun 工具平台</Title>
        <Text type="secondary">内部效率工具集合</Text>
      </div>
      <Row gutter={[20, 20]} justify="center">
        {visibleTools.map((tool) => (
          <Col key={tool.id} xs={24} sm={12} md={12}>
            <Card
              hoverable
              style={{ borderRadius: 12, border: "1px solid #e8ebe8", height: "100%" }}
              styles={{ body: { padding: "20px 24px", display: "flex", alignItems: "center", gap: 16, height: "100%" } }}
              onClick={() => navigate((toolRoutes[tool.id] || "/") + window.location.search)}
            >
              <div style={{
                width: 48, height: 48, borderRadius: 12, flexShrink: 0,
                background: tool.id === "l10n-compare"
                  ? "linear-gradient(135deg, #722ed1, #b37feb)"
                  : tool.id === "testcase-gen"
                  ? "linear-gradient(135deg, #fa8c16, #ffc069)"
                  : tool.id === "mermaid-chart"
                  ? "linear-gradient(135deg, #1890ff, #69c0ff)"
                  : tool.id === "req-analysis"
                  ? "linear-gradient(135deg, #13c2c2, #5cdbd3)"
                  : "linear-gradient(135deg, #52c41a, #73d13d)",
                display: "flex", alignItems: "center", justifyContent: "center",
              }}>
                {tool.icon === "DiffOutlined"
                  ? <DiffOutlined style={{ fontSize: 22, color: "#fff" }} />
                  : tool.icon === "ExperimentOutlined"
                  ? <ExperimentOutlined style={{ fontSize: 22, color: "#fff" }} />
                  : tool.icon === "ApartmentOutlined"
                  ? <ApartmentOutlined style={{ fontSize: 22, color: "#fff" }} />
                  : tool.icon === "ReadOutlined"
                  ? <ReadOutlined style={{ fontSize: 22, color: "#fff" }} />
                  : <CloudOutlined style={{ fontSize: 22, color: "#fff" }} />}
              </div>
              <div style={{ flex: 1, minWidth: 0 }}>
                <div style={{ fontSize: 15, fontWeight: 600, marginBottom: 4 }}>{tool.name}</div>
                <Text type="secondary" style={{ fontSize: 13 }} ellipsis={{ rows: 2 }}>{tool.description}</Text>
              </div>
              <RightOutlined style={{ color: "#bbb", fontSize: 12, flexShrink: 0 }} />
            </Card>
          </Col>
        ))}
      </Row>
    </div>
  );
}
