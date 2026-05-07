import { useState } from "react";
import { useNavigate, useLocation } from "react-router-dom";
import { ConfigProvider, Layout, Menu, Switch, theme } from "antd";
import { HomeOutlined, CloudOutlined, BulbOutlined, BulbFilled, DiffOutlined, ExperimentOutlined, ApartmentOutlined, ReadOutlined } from "@ant-design/icons";
import zhCN from "antd/locale/zh_CN";
import Home from "./pages/Home";
import OssChecker from "./pages/OssChecker";
import L10nCompare from "./pages/L10nCompare";
import TestCaseGen from "./pages/TestCaseGen";
import MermaidChart from "./pages/MermaidChart";
import ReqAnalysis from "./pages/ReqAnalysis";

const { Header, Content, Footer } = Layout;

export default function App() {
  const navigate = useNavigate();
  const location = useLocation();
  const navTo = (path) => navigate(path + location.search);
  const [dark, setDark] = useState(false);

  const isAdmin = location.search.includes("admin");

  const menuItems = [
    { key: "/", icon: <HomeOutlined />, label: "首页" },
    { key: "/oss-checker", icon: <CloudOutlined />, label: "OSS 资源检查" },
    { key: "/l10n-compare", icon: <DiffOutlined />, label: "多语言校对" },
    { key: "/testcase-gen", icon: <ExperimentOutlined />, label: "AI 用例生成" },
    ...(isAdmin ? [
      { key: "/mermaid-chart", icon: <ApartmentOutlined />, label: "流程图生成" },
      { key: "/req-analysis", icon: <ReadOutlined />, label: "需求梳理" },
    ] : []),
  ];

  const headerBg = dark ? "#141414" : "#fff";
  const headerBorder = dark ? "1px solid #303030" : "1px solid #e8e8e8";
  const contentBg = dark ? "#1a1a1a" : "#fff";
  const footerBg = dark ? "#141414" : "#fafafa";
  const footerBorder = dark ? "1px solid #303030" : "1px solid #e8e8e8";
  const titleColor = dark ? "#e0e0e0" : "#333";

  return (
    <ConfigProvider locale={zhCN} theme={{
      algorithm: dark ? theme.darkAlgorithm : theme.defaultAlgorithm,
      token: { colorPrimary: "#52c41a", borderRadius: 10 },
    }}>
      <Layout style={{ minHeight: "100vh" }}>
        <Header style={{
          display: "flex", alignItems: "center",
          background: dark ? "#141414" : "linear-gradient(135deg, #ffffff 0%, #f6ffed 100%)",
          padding: "0 40px", height: 60,
          borderBottom: headerBorder,
          boxShadow: dark ? "none" : "0 2px 8px rgba(82,196,26,0.08)",
        }}>
          <div
            style={{ display: "flex", alignItems: "center", gap: 12, cursor: "pointer", marginRight: 40 }}
            onClick={() => navTo("/")}
          >
            <img src="/logo.png" alt="HeyFun" style={{ width: 36, height: 36, borderRadius: 10, boxShadow: "0 2px 6px rgba(0,0,0,0.1)" }} />
            <span style={{ fontSize: 20, fontWeight: 800, color: titleColor, letterSpacing: 0.5 }}>HeyFun</span>
          </div>
          <Menu
            mode="horizontal"
            selectedKeys={[location.pathname]}
            items={menuItems}
            style={{ flex: 1, border: "none", background: "transparent", lineHeight: "60px", fontSize: 15, fontWeight: 500 }}
            onClick={({ key }) => navTo(key)}
          />
          <Switch
            checked={dark}
            onChange={setDark}
            checkedChildren={<BulbFilled />}
            unCheckedChildren={<BulbOutlined />}
            style={{ marginLeft: 8 }}
          />
        </Header>
        <Content style={{
          padding: "28px 40px",
          background: contentBg,
          minHeight: "calc(100vh - 56px - 48px)",
        }}>
          <div style={{ display: location.pathname === "/" ? "block" : "none" }}>
            <Home />
          </div>
          <div style={{ display: location.pathname === "/oss-checker" ? "block" : "none" }}>
            <OssChecker />
          </div>
          <div style={{ display: location.pathname === "/l10n-compare" ? "block" : "none" }}>
            <L10nCompare />
          </div>
          <div style={{ display: location.pathname === "/testcase-gen" ? "block" : "none" }}>
            <TestCaseGen />
          </div>
          <div style={{ display: location.pathname === "/mermaid-chart" ? "block" : "none" }}>
            <MermaidChart />
          </div>
          <div style={{ display: location.pathname === "/req-analysis" ? "block" : "none" }}>
            <ReqAnalysis />
          </div>
        </Content>
        <Footer style={{
          textAlign: "center", color: dark ? "#666" : "#999", fontSize: 13,
          background: footerBg,
          borderTop: footerBorder,
          padding: "12px 50px",
        }}>
          <span style={{ color: "#52c41a" }}>HeyFun</span> 工具平台 ©2026
        </Footer>
      </Layout>
    </ConfigProvider>
  );
}
