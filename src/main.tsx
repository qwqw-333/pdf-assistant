import { createRoot } from "react-dom/client";
import { useEffect } from "react";
import "./editor/style.css";

function Editor() {
  useEffect(() => { void import("./editor/app.js"); }, []);
  return (<div id="app">
<div id="startup" role="status"><strong>PDF Assistant</strong><progress aria-label="Запуск" /><span>Запускаем редактор…</span></div>
<header className="titlebar">
 <div className="quick" id="quick"></div>
 <div className="filename" id="filename">PDF Assistant</div>
 <div className="right" id="right"></div>
</header>
<nav className="doc-tabs" id="tabs" aria-label="PDF"></nav>
<nav className="modes" id="modes"></nav>
<div className="tools" id="tools"></div>
<main id="work" className="work">
 <aside id="sidebar" className="sidebar"><div className="side-head"><span id="side-title"></span><button className="iconbtn" id="hide-side" aria-label="Панель"></button></div><div className="thumb-list" id="thumbs"></div></aside>
 <div id="viewport" className="viewport"><div className="page-stack" id="stack"></div><div className="empty" id="empty" hidden><div className="empty-icon" id="empty-icon"></div><h1 id="empty-title"></h1><p id="empty-hint"></p><button className="primary" id="empty-open"></button></div></div>
 <div id="organizer" className="organizer" hidden><div id="grid" className="page-grid"></div></div>
</main>
<footer className="statusbar"><div id="status-left"></div><div id="status-right" className="zoom"></div></footer>
<div id="popup" className="popup" hidden></div><div id="toast" className="toast" role="status" hidden></div>
<div className="modal-backdrop" id="modal" hidden><div className="modal" role="dialog" aria-modal="true" id="modal-body"></div></div>
</div>
);
}
createRoot(document.getElementById("root")!).render(<Editor />);
