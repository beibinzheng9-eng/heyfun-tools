import { useState, useRef, useEffect, useCallback } from "react";
import { Typography, Button, message, Tooltip, Space, Select, Input, Modal, List, Empty } from "antd";
import {
  CopyOutlined,
  DownloadOutlined,
  DeleteOutlined,
  FullscreenOutlined,
  FullscreenExitOutlined,
  PictureOutlined,
  ZoomInOutlined,
  ZoomOutOutlined,
  AimOutlined,
  SaveOutlined,
  FolderOpenOutlined,
  FileTextOutlined,
} from "@ant-design/icons";
import mermaid from "mermaid";

const { Text } = Typography;
const { TextArea } = Input;

const TEMPLATES = {
  flowchart_tb: `flowchart TB
    A([开始]) --> B[步骤一]
    B --> C{条件判断}
    C -->|是| D[处理A]
    C -->|否| E[处理B]
    D & E --> F([结束])`,
  flowchart_lr: `flowchart LR
    A([开始]) --> B[步骤一]
    B --> C{条件判断}
    C -->|是| D[处理A]
    C -->|否| E[处理B]
    D & E --> F([结束])`,
  sequence: `sequenceDiagram
    participant 用户
    participant 前端
    participant 后端
    participant 数据库
    用户->>前端: 发起请求
    前端->>后端: API 调用
    后端->>数据库: 查询数据
    数据库-->>后端: 返回结果
    后端-->>前端: 响应数据
    前端-->>用户: 展示结果`,
  class: `classDiagram
    class Animal {
        +String name
        +int age
        +makeSound()
    }
    class Dog {
        +fetch()
    }
    class Cat {
        +purr()
    }
    Animal <|-- Dog
    Animal <|-- Cat`,
  state: `stateDiagram-v2
    [*] --> 待处理
    待处理 --> 处理中: 开始处理
    处理中 --> 已完成: 处理成功
    处理中 --> 失败: 处理出错
    失败 --> 处理中: 重试
    已完成 --> [*]`,
  gantt: `gantt
    title 项目计划
    dateFormat YYYY-MM-DD
    section 设计
        需求分析     :a1, 2025-01-01, 7d
        UI 设计      :a2, after a1, 5d
    section 开发
        前端开发     :b1, after a2, 10d
        后端开发     :b2, after a2, 12d
    section 测试
        集成测试     :c1, after b2, 5d`,
  pie: `pie title 浏览器市场份额
    "Chrome" : 65
    "Safari" : 19
    "Firefox" : 4
    "Edge" : 4
    "其他" : 8`,
};

const TEMPLATE_OPTIONS = [
  { value: "flowchart_tb", label: "流程图（上下）" },
  { value: "flowchart_lr", label: "流程图（左右）" },
  { value: "sequence", label: "时序图" },
  { value: "class", label: "类图" },
  { value: "state", label: "状态图" },
  { value: "gantt", label: "甘特图" },
  { value: "pie", label: "饼图" },
];

const DEFAULT_CODE = TEMPLATES.flowchart_tb;
const MIN_SCALE = 0.2;
const MAX_SCALE = 5;

export default function MermaidChart() {
  const [code, setCode] = useState(DEFAULT_CODE);
  const [error, setError] = useState("");
  const [fullscreen, setFullscreen] = useState(false);
  const [scale, setScale] = useState(1);
  const [translate, setTranslate] = useState({ x: 0, y: 0 });
  const [notes, setNotes] = useState("");
  const [noteSaveName, setNoteSaveName] = useState("");
  const [savedNotes, setSavedNotes] = useState([]);
  const [showNotes, setShowNotes] = useState(false);
  const [showSavedList, setShowSavedList] = useState(false);
  const [showSaveModal, setShowSaveModal] = useState(false);

  const svgContainerRef = useRef(null);
  const viewportRef = useRef(null);
  const renderIdRef = useRef(0);
  const rawSvgRef = useRef("");
  // 原始 SVG 的固有尺寸
  const svgNaturalSize = useRef({ w: 0, h: 0 });
  const dragRef = useRef({ dragging: false, startX: 0, startY: 0, startTx: 0, startTy: 0 });

  useEffect(() => {
    mermaid.initialize({
      startOnLoad: false,
      theme: "default",
      securityLevel: "loose",
      fontFamily: '-apple-system, BlinkMacSystemFont, "Segoe UI", Roboto, sans-serif',
    });
  }, []);

  // 通过修改 SVG 的 width/height 属性来缩放，而不是 CSS transform
  // 这样浏览器以目标尺寸原生渲染矢量图，文字和线条始终清晰
  const applySvgSize = useCallback((s) => {
    if (!svgContainerRef.current) return;
    const svgEl = svgContainerRef.current.querySelector("svg");
    if (!svgEl) return;
    const { w, h } = svgNaturalSize.current;
    if (!w || !h) return;
    svgEl.setAttribute("width", String(w * s));
    svgEl.setAttribute("height", String(h * s));
  }, []);

  const fitToView = useCallback(() => {
    if (!svgContainerRef.current || !viewportRef.current) return;
    const { w, h } = svgNaturalSize.current;
    if (!w || !h) return;

    const vw = viewportRef.current.clientWidth;
    const vh = viewportRef.current.clientHeight;
    const padding = 48;
    const fitScale = Math.min((vw - padding) / w, (vh - padding) / h, 1.5);
    const newScale = Math.max(MIN_SCALE, Math.min(MAX_SCALE, fitScale));

    applySvgSize(newScale);
    setScale(newScale);
    setTranslate({
      x: (vw - w * newScale) / 2,
      y: (vh - h * newScale) / 2,
    });
  }, [applySvgSize]);

  const renderChart = useCallback(async (source) => {
    if (!svgContainerRef.current) return;
    const id = ++renderIdRef.current;

    try {
      await mermaid.parse(source);
      const { svg } = await mermaid.render(`mermaid-${id}`, source);
      if (id === renderIdRef.current) {
        rawSvgRef.current = svg;
        svgContainerRef.current.innerHTML = svg;

        // 读取原始尺寸
        const svgEl = svgContainerRef.current.querySelector("svg");
        if (svgEl) {
          // 优先从 viewBox 取原始尺寸
          const vb = svgEl.getAttribute("viewBox");
          if (vb) {
            const parts = vb.split(/[\s,]+/);
            svgNaturalSize.current = { w: parseFloat(parts[2]) || 800, h: parseFloat(parts[3]) || 600 };
          } else {
            svgNaturalSize.current = {
              w: parseFloat(svgEl.getAttribute("width")) || svgEl.getBoundingClientRect().width || 800,
              h: parseFloat(svgEl.getAttribute("height")) || svgEl.getBoundingClientRect().height || 600,
            };
          }
          // 确保 viewBox 存在，这样修改 width/height 时能正确缩放
          if (!vb) {
            const { w, h } = svgNaturalSize.current;
            svgEl.setAttribute("viewBox", `0 0 ${w} ${h}`);
          }
        }

        setError("");
        requestAnimationFrame(fitToView);
      }
    } catch (e) {
      if (id === renderIdRef.current) {
        setError(e?.message || "语法错误");
      }
    }
  }, [fitToView]);

  useEffect(() => {
    const trimmed = code.trim();
    if (!trimmed) {
      if (svgContainerRef.current) svgContainerRef.current.innerHTML = "";
      rawSvgRef.current = "";
      svgNaturalSize.current = { w: 0, h: 0 };
      setError("");
      return;
    }
    const timer = setTimeout(() => renderChart(trimmed), 400);
    return () => clearTimeout(timer);
  }, [code, renderChart]);

  // ========== 缩放 & 拖拽 ==========

  const handleWheel = useCallback((e) => {
    e.preventDefault();
    const rect = viewportRef.current.getBoundingClientRect();
    const mouseX = e.clientX - rect.left;
    const mouseY = e.clientY - rect.top;

    const delta = e.deltaY > 0 ? 0.9 : 1.1;
    setScale((prev) => {
      const next = Math.max(MIN_SCALE, Math.min(MAX_SCALE, prev * delta));
      const ratio = next / prev;
      setTranslate((t) => ({
        x: mouseX - ratio * (mouseX - t.x),
        y: mouseY - ratio * (mouseY - t.y),
      }));
      // 直接修改 SVG 尺寸
      requestAnimationFrame(() => applySvgSize(next));
      return next;
    });
  }, [applySvgSize]);

  useEffect(() => {
    const el = viewportRef.current;
    if (!el) return;
    el.addEventListener("wheel", handleWheel, { passive: false });
    return () => el.removeEventListener("wheel", handleWheel);
  }, [handleWheel]);

  const handleMouseDown = useCallback((e) => {
    if (e.button !== 0) return;
    dragRef.current = {
      dragging: true,
      startX: e.clientX,
      startY: e.clientY,
      startTx: translate.x,
      startTy: translate.y,
    };
  }, [translate]);

  useEffect(() => {
    const handleMouseMove = (e) => {
      const d = dragRef.current;
      if (!d.dragging) return;
      setTranslate({
        x: d.startTx + (e.clientX - d.startX),
        y: d.startTy + (e.clientY - d.startY),
      });
    };
    const handleMouseUp = () => {
      dragRef.current.dragging = false;
    };
    window.addEventListener("mousemove", handleMouseMove);
    window.addEventListener("mouseup", handleMouseUp);
    return () => {
      window.removeEventListener("mousemove", handleMouseMove);
      window.removeEventListener("mouseup", handleMouseUp);
    };
  }, []);

  const zoomTo = useCallback((newScale) => {
    setScale(newScale);
    applySvgSize(newScale);
  }, [applySvgSize]);

  const zoomIn = () => zoomTo(Math.min(MAX_SCALE, scale * 1.25));
  const zoomOut = () => zoomTo(Math.max(MIN_SCALE, scale / 1.25));

  // ========== 导出 ==========

  const getFullSvgForExport = () => {
    if (!rawSvgRef.current) return null;
    const parser = new DOMParser();
    const doc = parser.parseFromString(rawSvgRef.current, "image/svg+xml");
    const svgEl = doc.querySelector("svg");
    if (!svgEl) return null;

    const { w, h } = svgNaturalSize.current;
    if (w && h) {
      svgEl.setAttribute("width", String(w));
      svgEl.setAttribute("height", String(h));
      if (!svgEl.getAttribute("viewBox")) {
        svgEl.setAttribute("viewBox", `0 0 ${w} ${h}`);
      }
    }

    const rect = doc.createElementNS("http://www.w3.org/2000/svg", "rect");
    rect.setAttribute("width", "100%");
    rect.setAttribute("height", "100%");
    rect.setAttribute("fill", "#ffffff");
    svgEl.insertBefore(rect, svgEl.firstChild);

    return svgEl;
  };

  const handleExportSVG = () => {
    const svgEl = getFullSvgForExport();
    if (!svgEl) { message.warning("没有可导出的图表"); return; }
    const svgData = new XMLSerializer().serializeToString(svgEl);
    const blob = new Blob([svgData], { type: "image/svg+xml;charset=utf-8" });
    const url = URL.createObjectURL(blob);
    const a = document.createElement("a");
    a.href = url;
    a.download = "flowchart.svg";
    a.click();
    URL.revokeObjectURL(url);
    message.success("SVG 已导出");
  };

  const handleExportPNG = async () => {
    const svgEl = getFullSvgForExport();
    if (!svgEl) { message.warning("没有可导出的图表"); return; }

    const w = parseFloat(svgEl.getAttribute("width")) || 800;
    const h = parseFloat(svgEl.getAttribute("height")) || 600;
    const pngScale = 3;

    // 将所有样式内联，确保导出一致
    const svgData = new XMLSerializer().serializeToString(svgEl);

    // 使用 Blob + createImageBitmap 方式（支持 foreignObject）
    const svgBlob = new Blob([svgData], { type: "image/svg+xml;charset=utf-8" });

    try {
      // 尝试用 createImageBitmap（现代浏览器支持，能处理 foreignObject）
      const bitmap = await createImageBitmap(svgBlob, { resizeWidth: w * pngScale, resizeHeight: h * pngScale });
      const canvas = document.createElement("canvas");
      canvas.width = w * pngScale;
      canvas.height = h * pngScale;
      const ctx = canvas.getContext("2d");
      ctx.fillStyle = "#ffffff";
      ctx.fillRect(0, 0, canvas.width, canvas.height);
      ctx.drawImage(bitmap, 0, 0);

      canvas.toBlob((blob) => {
        const url = URL.createObjectURL(blob);
        const a = document.createElement("a");
        a.href = url;
        a.download = "flowchart.png";
        a.click();
        URL.revokeObjectURL(url);
        message.success("PNG 已导出");
      }, "image/png");
    } catch (e) {
      // 降级方案：用 data URL + img
      const svgBase64 = btoa(unescape(encodeURIComponent(svgData)));
      const dataUrl = `data:image/svg+xml;base64,${svgBase64}`;
      const img = new Image();
      img.onload = () => {
        const canvas = document.createElement("canvas");
        canvas.width = w * pngScale;
        canvas.height = h * pngScale;
        const ctx = canvas.getContext("2d");
        ctx.scale(pngScale, pngScale);
        ctx.fillStyle = "#ffffff";
        ctx.fillRect(0, 0, w, h);
        ctx.drawImage(img, 0, 0, w, h);
        canvas.toBlob((blob) => {
          const url = URL.createObjectURL(blob);
          const a = document.createElement("a");
          a.href = url;
          a.download = "flowchart.png";
          a.click();
          URL.revokeObjectURL(url);
          message.success("PNG 已导出");
        }, "image/png");
      };
      img.onerror = () => {
        // 最终降级：直接导出 SVG
        message.warning("PNG 导出受限，已改为导出 SVG");
        handleExportSVG();
      };
      img.src = dataUrl;
    }
  };

  const handleCopy = () => {
    navigator.clipboard.writeText(code).then(() => message.success("已复制到剪贴板"));
  };

  const handleClear = () => {
    setCode("");
    setError("");
    rawSvgRef.current = "";
    svgNaturalSize.current = { w: 0, h: 0 };
    if (svgContainerRef.current) svgContainerRef.current.innerHTML = "";
  };

  const handleTemplate = (key) => {
    if (key && TEMPLATES[key]) setCode(TEMPLATES[key]);
  };

  const scalePercent = Math.round(scale * 100);

  // 笔记功能
  const handleSaveNote = async () => {
    const name = noteSaveName.trim() || new Date().toLocaleString("zh-CN").replace(/[/:]/g, "-");
    try {
      const resp = await fetch("/api/mermaid/notes", {
        method: "POST", headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ name, code, notes }),
      });
      const data = await resp.json();
      if (data.ok) { message.success(`已保存: ${data.name}`); setNoteSaveName(""); }
    } catch (e) { message.error("保存失败"); }
  };

  const handleLoadNotesList = async () => {
    try {
      const resp = await fetch("/api/mermaid/notes");
      const data = await resp.json();
      setSavedNotes(data.notes || []);
      setShowSavedList(true);
    } catch (e) { message.error("加载失败"); }
  };

  const handleLoadNote = async (name) => {
    try {
      const resp = await fetch(`/api/mermaid/notes/${name}`);
      const data = await resp.json();
      if (data.code !== undefined) { setCode(data.code); setNotes(data.notes || ""); setShowSavedList(false); setShowNotes(true); message.success(`已加载: ${name}`); }
    } catch (e) { message.error("加载失败"); }
  };

  const handleDeleteNote = async (name) => {
    try {
      await fetch(`/api/mermaid/notes/${name}`, { method: "DELETE" });
      setSavedNotes(savedNotes.filter((n) => n.name !== name));
      message.success("已删除");
    } catch (e) { message.error("删除失败"); }
  };

  return (
    <div style={{ height: "calc(100vh - 160px)", display: "flex", flexDirection: "column", gap: 12 }}>
      {/* 工具栏 */}
      <div style={{ display: "flex", alignItems: "center", justifyContent: "space-between", padding: "8px 0" }}>
        <Space size={8}>
          <Text strong style={{ fontSize: 16 }}>Mermaid 图表生成器</Text>
          <Select
            placeholder="选择模板"
            options={TEMPLATE_OPTIONS}
            onChange={handleTemplate}
            style={{ width: 160 }}
            allowClear
            size="small"
          />
        </Space>
        <Space size={4}>
          <Tooltip title="复制代码"><Button size="small" icon={<CopyOutlined />} onClick={handleCopy} /></Tooltip>
          <Tooltip title="导出 SVG"><Button size="small" icon={<DownloadOutlined />} onClick={handleExportSVG} /></Tooltip>
          <Tooltip title="导出 PNG"><Button size="small" icon={<PictureOutlined />} onClick={handleExportPNG} /></Tooltip>
          <Tooltip title="清空"><Button size="small" icon={<DeleteOutlined />} onClick={handleClear} danger /></Tooltip>
          <Tooltip title={fullscreen ? "退出全屏" : "预览全屏"}>
            <Button size="small" icon={fullscreen ? <FullscreenExitOutlined /> : <FullscreenOutlined />} onClick={() => setFullscreen(!fullscreen)} />
          </Tooltip>
          <Tooltip title="保存"><Button size="small" icon={<SaveOutlined />} onClick={() => setShowSaveModal(true)} /></Tooltip>
          <Tooltip title="历史记录"><Button size="small" icon={<FolderOpenOutlined />} onClick={handleLoadNotesList} /></Tooltip>
        </Space>
      </div>

      {/* 主体 */}
      <div style={{ flex: 1, display: "flex", gap: 12, minHeight: 0, position: "relative" }}>
        {/* 编辑区 */}
        <div style={{
          width: fullscreen ? 0 : "40%", overflow: "hidden", transition: "width 0.3s ease",
          display: "flex", flexDirection: "column", borderRadius: 10, border: "1px solid #e8e8e8",
        }}>
          <div style={{
            padding: "8px 14px", background: "#fafafa", borderBottom: "1px solid #e8e8e8",
            fontSize: 13, fontWeight: 500, color: "#666",
            display: "flex", alignItems: "center", justifyContent: "space-between",
          }}>
            <span>📝 代码</span>
            <Text type="secondary" style={{ fontSize: 11 }}>支持 Mermaid 语法</Text>
          </div>
          <textarea
            value={code}
            onChange={(e) => setCode(e.target.value)}
            spellCheck={false}
            style={{
              flex: 1, resize: "none", border: "none", outline: "none", padding: "14px 16px",
              fontFamily: "'SF Mono', 'Fira Code', 'Cascadia Code', Menlo, monospace",
              fontSize: 13, lineHeight: 1.7, background: "#fdfdfd", color: "#333", tabSize: 4,
            }}
            placeholder="在此粘贴 Mermaid 代码..."
          />
          {error && (
            <div style={{
              padding: "8px 14px", background: "#fff2f0", borderTop: "1px solid #ffccc7",
              color: "#ff4d4f", fontSize: 12, maxHeight: 80, overflow: "auto",
            }}>
              ⚠️ {error}
            </div>
          )}
        </div>

        {/* 预览区 */}
        <div style={{
          flex: 1, borderRadius: 10, border: "1px solid #e8e8e8",
          display: "flex", flexDirection: "column", overflow: "hidden",
          ...(fullscreen ? {
            position: "fixed", top: 0, left: 0, right: 0, bottom: 0,
            zIndex: 1000, borderRadius: 0, background: "#fff",
          } : {}),
        }}>
          <div style={{
            padding: "8px 14px", background: "#fafafa", borderBottom: "1px solid #e8e8e8",
            fontSize: 13, fontWeight: 500, color: "#666",
            display: "flex", alignItems: "center", justifyContent: "space-between",
          }}>
            <span>📊 预览</span>
            <Space size={4}>
              <Tooltip title="缩小"><Button size="small" icon={<ZoomOutOutlined />} onClick={zoomOut} type="text" /></Tooltip>
              <Text type="secondary" style={{ fontSize: 11, minWidth: 36, textAlign: "center", userSelect: "none" }}>{scalePercent}%</Text>
              <Tooltip title="放大"><Button size="small" icon={<ZoomInOutlined />} onClick={zoomIn} type="text" /></Tooltip>
              <Tooltip title="自适应"><Button size="small" icon={<AimOutlined />} onClick={fitToView} type="text" /></Tooltip>
              {fullscreen && (
                <Button size="small" icon={<FullscreenExitOutlined />} onClick={() => setFullscreen(false)}>退出全屏</Button>
              )}
            </Space>
          </div>

          {/* 画布：用 translate 定位，不用 CSS scale */}
          <div
            ref={viewportRef}
            onMouseDown={handleMouseDown}
            style={{
              flex: 1, overflow: "hidden", position: "relative",
              cursor: dragRef.current.dragging ? "grabbing" : "grab",
              background: "radial-gradient(circle, #e0e0e0 1px, transparent 1px)",
              backgroundSize: "20px 20px",
            }}
          >
            <div
              ref={svgContainerRef}
              style={{
                position: "absolute",
                top: 0,
                left: 0,
                transform: `translate(${translate.x}px, ${translate.y}px)`,
                willChange: "transform",
              }}
            />
          </div>
        </div>
      </div>
      {/* 保存命名弹窗 */}
      <Modal title="保存" open={showSaveModal} onCancel={() => setShowSaveModal(false)} onOk={() => { handleSaveNote(); setShowSaveModal(false); }} okText="保存" cancelText="取消">
        <Input placeholder="输入保存名称" value={noteSaveName} onChange={(e) => setNoteSaveName(e.target.value)} onPressEnter={() => { handleSaveNote(); setShowSaveModal(false); }} autoFocus />
      </Modal>

      {/* 历史记录弹窗 */}
      <Modal title="历史记录" open={showSavedList} onCancel={() => setShowSavedList(false)} footer={null} width={500}>
        {savedNotes.length === 0 ? <Empty description="暂无" /> : (
          <List dataSource={savedNotes} renderItem={(item) => (
            <List.Item actions={[
              <Button type="link" onClick={() => handleLoadNote(item.name)}>加载</Button>,
              <Button type="link" danger onClick={() => handleDeleteNote(item.name)}>删除</Button>,
            ]}>
              <List.Item.Meta title={item.name} description={item.modified} />
            </List.Item>
          )} />
        )}
      </Modal>
    </div>
  );
}
