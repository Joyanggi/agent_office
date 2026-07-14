const canvas = document.getElementById("office-canvas");
const ctx = canvas.getContext("2d");
ctx.imageSmoothingEnabled = false;
const LOGICAL_WIDTH = 1280;
const LOGICAL_HEIGHT = 720;
const isNativeShell = new URLSearchParams(location.search).get("native") === "1";
document.body.classList.toggle("native-shell", isNativeShell);

const ui = {
  officeName: document.getElementById("office-name"),
  online: document.getElementById("online-chip"),
  provider: document.getElementById("provider-chip"),
  execution: document.getElementById("execution-chip"),
  discord: document.getElementById("discord-chip"),
  clock: document.getElementById("office-clock"),
  sessionCount: document.getElementById("session-count"),
  workerCount: document.getElementById("worker-count"),
  workerWindow: document.getElementById("worker-window"),
  topTaskCount: document.getElementById("task-count-top"),
  topApprovalCount: document.getElementById("approval-count-top"),
  riskCount: document.getElementById("risk-count"),
  phaseIcon: document.getElementById("phase-icon"),
  phaseLabel: document.getElementById("phase-label"),
  weatherLabel: document.getElementById("weather-label"),
  hudSummary: document.getElementById("hud-summary"),
  agentDock: document.getElementById("agent-dock"),
  agentFocus: document.getElementById("agent-focus"),
  inspectorTitle: document.getElementById("inspector-title"),
  selectedStatusDot: document.getElementById("selected-status-dot"),
  agentMessageOpen: document.getElementById("agent-message-open"),
  agentMessageForm: document.getElementById("agent-message-form"),
  agentMessage: document.getElementById("agent-message"),
  messageTargetLabel: document.getElementById("message-target-label"),
  projectCount: document.getElementById("project-count"),
  projectMiniList: document.getElementById("project-mini-list"),
  taskCount: document.getElementById("task-count"),
  taskMiniList: document.getElementById("task-mini-list"),
  taskBoardTitle: document.getElementById("task-board-title"),
  metricCost: document.getElementById("metric-cost"),
  metricCalls: document.getElementById("metric-calls"),
  metricInput: document.getElementById("metric-input"),
  metricOutput: document.getElementById("metric-output"),
  metricCacheRead: document.getElementById("metric-cache-read"),
  metricCacheWrite: document.getElementById("metric-cache-write"),
  agentLoadList: document.getElementById("agent-load-list"),
  approvalBadge: document.getElementById("approval-badge"),
  drawer: document.getElementById("drawer"),
  drawerKicker: document.getElementById("drawer-kicker"),
  drawerTitle: document.getElementById("drawer-title"),
  taskProject: document.getElementById("task-project"),
  taskForm: document.getElementById("task-form"),
  taskMessage: document.getElementById("task-message"),
  projectForm: document.getElementById("project-form"),
  projectMessage: document.getElementById("project-message"),
  projectList: document.getElementById("project-list"),
  modelGroups: document.getElementById("model-groups"),
  modelMessage: document.getElementById("model-message"),
  approvalList: document.getElementById("approval-list"),
  eventFeed: document.getElementById("event-feed"),
  demoButton: document.getElementById("demo-button"),
  toast: document.getElementById("toast"),
};

const office = {
  name: "Agent Office",
  agents: [],
  states: new Map(),
  projects: [],
  tasks: [],
  events: [],
  approvals: [],
  usage: { today: {}, by_agent: [], quotas: [] },
  models: { providers: {}, assignments: [] },
  actors: new Map(),
  selectedAgentId: null,
  providerMode: "mock",
  modelExecution: false,
  runtime: { capacity: 3, active_jobs: 0, waiting_jobs: 0, configured_residents: 5, max_dynamic_agents: 7 },
  discordAssumedConnected: true,
  messageTargetId: "system",
  drawer: null,
  canvasTransform: { dpr: 1, scale: 1, offsetX: 0, offsetY: 0 },
};

const homes = {
  "finance-desk": [165, 285],
  "server-room": [425, 300],
  "pm-desk": [885, 300],
  "chief-desk": [650, 405],
  "agency-desk": [305, 480],
  "subpm-pod-1": [787, 532],
  "subpm-pod-2": [992, 532],
  "subpm-pod-3": [787, 650],
  "subpm-pod-4": [992, 650],
  "subpm-assist-1": [845, 546],
  "subpm-assist-2": [1050, 546],
  "subpm-assist-3": [845, 664],
  "subpm-assist-4": [1050, 664],
  "qa-desk": [540, 530],
  "meeting-room": [650, 430],
  "library": [1100, 445],
  "lobby": [630, 680],
};

const wanderSpots = [
  [625, 640], [425, 420], [650, 430], [330, 605], [900, 650], [1060, 390], [210, 420],
];

function agentKind(agent) {
  if (agent?.kind) return agent.kind;
  if (agent?.id?.startsWith("subpm-")) return "subpm";
  if (agent?.id?.startsWith("codex-")) return "codex_worker";
  if (agent?.id?.startsWith("dispatch-")) return "dispatch_bot";
  return agent?.id || "chief";
}

const roleGlyph = { chief: "M", finance: "F", pm: "P", system: "S", agency: "A", subpm: "p", codex_worker: "X", dispatch_bot: "d" };
const characterLooks = {
  chief: { jacket: "#202534", shirt: "#f2eee5", accent: "#ef5b64", pants: "#161b28", hair: "#26212b", skin: "#efb58c", style: "part" },
  finance: { jacket: "#2c7557", shirt: "#f3f0e5", accent: "#f0c86d", pants: "#263b35", hair: "#4b3029", skin: "#e9ad83", style: "wave" },
  pm: { jacket: "#3d6d9a", shirt: "#f4f0e8", accent: "#65bdf0", pants: "#273650", hair: "#282431", skin: "#efb58c", style: "side" },
  system: { jacket: "#236f72", shirt: "#e9f1ef", accent: "#6ee7d8", pants: "#223b46", hair: "#202932", skin: "#dca27d", style: "short" },
  agency: { jacket: "#9a3f5d", shirt: "#f5eee9", accent: "#ec7692", pants: "#4a2939", hair: "#3d232d", skin: "#efb68d", style: "bob" },
  subpm: { jacket: "#3688a7", shirt: "#f4f1e8", accent: "#85d6ff", pants: "#293c50", hair: "#51352e", skin: "#edb087", style: "wave" },
  codex_worker: { jacket: "#367db5", shirt: "#f4f0e8", accent: "#70c9ec", pants: "#26334a", hair: "#2a2630", skin: "#f0b58b", style: "short" },
  dispatch_bot: { jacket: "#9a3f5d", shirt: "#f5eee9", accent: "#ec7692", pants: "#4a2939", hair: "#3d232d", skin: "#efb68d", style: "bob" },
};
const idleThoughts = {
  chief: ["오늘 우선순위를 다시 볼게요.", "승인 대기 업무를 확인 중이에요."],
  finance: ["모델 비용을 확인하고 있어요.", "예산이 큰 작업은 없는지 볼게요."],
  pm: ["프로젝트별 다음 일을 정리 중이에요.", "SubPM이 필요한 업무를 볼게요."],
  system: ["세션과 큐는 정상이에요.", "worktree 상태를 점검 중이에요."],
  agency: ["Discord 인박스를 보고 있어요.", "반복 업무 배분을 정리 중이에요."],
};
const idleActivities = {
  chief: "승인·보고 대기",
  finance: "비용·사용량 점검",
  pm: "프로젝트 우선순위 정리",
  system: "세션·스케줄러 감시",
  agency: "Discord·디스패치 감시",
  subpm: "프로젝트 호출 대기",
  codex_worker: "구현 호출 대기",
  dispatch_bot: "파견 호출 대기",
};

function visibleAgents() {
  return office.agents.filter((agent) => {
    if (agent.residency === "resident") return true;
    const state = office.states.get(agent.id);
    const actor = office.actors.get(agent.id);
    return Boolean((state && state.status !== "idle") || (actor?.departUntil || 0) > Date.now());
  });
}

const drawerMeta = {
  task: ["CEO DESK", "새 업무 지시"],
  project: ["PROJECT GARAGE", "프로젝트 등록"],
  model: ["MODEL ROUTER", "직원별 모델 설정"],
  approval: ["APPROVAL GATE", "대표 승인 대기"],
  radio: ["DISPATCH RADIO", "사무실 대화 기록"],
};

function color(hex, alpha = 1) {
  if (alpha === 1) return hex;
  const value = hex.replace("#", "");
  const int = Number.parseInt(value.length === 3 ? value.split("").map((c) => c + c).join("") : value, 16);
  return `rgba(${(int >> 16) & 255},${(int >> 8) & 255},${int & 255},${alpha})`;
}

function resizeCanvas() {
  const bounds = canvas.getBoundingClientRect();
  if (!bounds.width || !bounds.height) return;
  const dpr = Math.min(Math.max(window.devicePixelRatio || 1, 1), 3);
  const width = Math.max(1, Math.round(bounds.width * dpr));
  const height = Math.max(1, Math.round(bounds.height * dpr));
  if (canvas.width !== width || canvas.height !== height) {
    canvas.width = width;
    canvas.height = height;
  }
  const scale = Math.min(width / LOGICAL_WIDTH, height / LOGICAL_HEIGHT);
  office.canvasTransform = {
    dpr,
    scale,
    offsetX: Math.round((width - LOGICAL_WIDTH * scale) / 2),
    offsetY: Math.round((height - LOGICAL_HEIGHT * scale) / 2),
  };
  ctx.imageSmoothingEnabled = false;
}

function beginCanvasFrame() {
  const transform = office.canvasTransform;
  ctx.setTransform(1, 0, 0, 1, 0, 0);
  ctx.fillStyle = "#080d17";
  ctx.fillRect(0, 0, canvas.width, canvas.height);
  ctx.setTransform(
    transform.scale,
    0,
    0,
    transform.scale,
    transform.offsetX,
    transform.offsetY,
  );
  ctx.imageSmoothingEnabled = false;
}

function rect(x, y, w, h, fill, stroke = null, line = 2) {
  ctx.fillStyle = fill;
  ctx.fillRect(Math.round(x), Math.round(y), Math.round(w), Math.round(h));
  if (stroke) {
    ctx.lineWidth = line;
    ctx.strokeStyle = stroke;
    ctx.strokeRect(Math.round(x), Math.round(y), Math.round(w), Math.round(h));
  }
}

function line(x1, y1, x2, y2, stroke, width = 2) {
  ctx.beginPath();
  ctx.moveTo(Math.round(x1), Math.round(y1));
  ctx.lineTo(Math.round(x2), Math.round(y2));
  ctx.lineWidth = width;
  ctx.strokeStyle = stroke;
  ctx.stroke();
}

function text(value, x, y, fill, size = 11, align = "left", weight = "bold") {
  ctx.font = `${weight} ${size}px OfficeMono, monospace`;
  ctx.fillStyle = fill;
  ctx.textAlign = align;
  ctx.textBaseline = "alphabetic";
  ctx.fillText(String(value), Math.round(x), Math.round(y));
}

function themeForNow() {
  const hour = new Date().getHours();
  const themes = {
    dawn: { key: "dawn", label: "아침", icon: "◐", sky: "#e58c78", high: "#f6c18b", window: "#edaa7d", light: "#f7dd9a" },
    day: { key: "day", label: "오후", icon: "☀", sky: "#75b9d8", high: "#c4e4e5", window: "#89c7df", light: "#ffe39a" },
    sunset: { key: "sunset", label: "저녁", icon: "◒", sky: "#9b6787", high: "#ef947b", window: "#d67976", light: "#ffd27c" },
    night: { key: "night", label: "밤", icon: "✦", sky: "#151d3c", high: "#34345d", window: "#202a50", light: "#f0c66e" },
  };
  const preview = new URLSearchParams(location.search).get("phase");
  if (themes[preview]) return themes[preview];
  if (hour >= 5 && hour < 8) return themes.dawn;
  if (hour >= 8 && hour < 17) return themes.day;
  if (hour >= 17 && hour < 20) return themes.sunset;
  return themes.night;
}

function drawSkyline(theme) {
  const gradient = ctx.createLinearGradient(0, 0, 0, 148);
  gradient.addColorStop(0, theme.sky);
  gradient.addColorStop(1, theme.high);
  rect(0, 0, 1280, 150, gradient);
  if (theme.key === "night") {
    for (let i = 0; i < 34; i += 1) {
      const x = (i * 157 + 41) % 1260;
      const y = (i * 53 + 18) % 92;
      rect(x, y, i % 3 ? 2 : 3, i % 3 ? 2 : 3, i % 4 ? "#d7dcff" : "#f3cb72");
    }
    rect(1135, 28, 25, 25, "#f7e5a5");
    rect(1126, 21, 19, 25, theme.sky);
  } else {
    rect(theme.key === "dawn" ? 155 : 1070, 27, 34, 34, theme.key === "sunset" ? "#ffb56b" : "#fff2ae");
  }
  const buildings = [
    [0, 82, 96, 68], [82, 58, 72, 92], [143, 91, 96, 59], [230, 45, 58, 105],
    [276, 71, 120, 79], [385, 29, 74, 121], [449, 83, 92, 67], [529, 53, 125, 97],
    [646, 76, 68, 74], [704, 38, 85, 112], [780, 68, 120, 82], [890, 48, 63, 102],
    [944, 88, 105, 62], [1038, 39, 88, 111], [1116, 69, 75, 81], [1180, 51, 100, 99],
  ];
  buildings.forEach(([x, y, w, h], index) => {
    const fill = theme.key === "day" ? (index % 3 === 0 ? "#4d6673" : "#536d78") : (index % 2 ? "#20263b" : "#272b43");
    rect(x, y, w, h, fill);
    for (let wy = y + 10; wy < 145; wy += 15) {
      for (let wx = x + 9; wx < x + w - 6; wx += 14) {
        const on = ((wx + wy + index) % 5) < 3;
        rect(wx, wy, 5, 6, on && theme.key !== "day" ? "#eac56d" : color("#bfd9dc", .3));
      }
    }
  });
  rect(0, 144, 1280, 12, "#11192a");
  for (let x = 0; x < 1280; x += 256) rect(x + 4, 7, 248, 142, color("#bde7ef", .07), "#2a3850", 3);
}

function drawFloor(theme) {
  rect(0, 156, 1280, 564, theme.key === "night" ? "#27324d" : "#394967");
  for (let y = 156; y < 720; y += 28) {
    for (let x = 0; x < 1280; x += 28) {
      if ((x / 28 + y / 28) % 2 === 0) rect(x, y, 28, 28, color("#8796ad", theme.key === "night" ? .035 : .055));
    }
  }
  rect(18, 170, 1244, 532, "transparent", "#111827", 5);
  rect(32, 175, 1216, 12, theme.key === "night" ? "#39455f" : "#63728b");
  rect(470, 375, 390, 220, theme.key === "night" ? "#2b3050" : "#3d4b70", "#65708a", 2);
  for (let x = 480; x < 850; x += 24) line(x, 380, x, 590, color("#9ea8bf", .08), 1);
  for (let y = 385; y < 590; y += 24) line(475, y, 855, y, color("#9ea8bf", .08), 1);
}

function agentStateAt(location) {
  return [...office.states.values()].find((state) => state.location === location && ["working", "walking", "waiting", "parked", "error"].includes(state.status));
}

function drawDesk(x, y, label, location, accent) {
  const active = agentStateAt(location);
  if (active) {
    rect(x - 18, y - 64, 166, 122, color(accent, .16), color(accent, .9), 3);
    rect(x - 10, y - 55, 150, 5, color(accent, .8));
  }
  rect(x, y, 132, 48, "#7f5743", "#111827", 3);
  rect(x + 7, y + 8, 118, 7, "#a77552");
  rect(x + 13, y + 47, 11, 22, "#533c35", "#111827", 2);
  rect(x + 108, y + 47, 11, 22, "#533c35", "#111827", 2);
  rect(x + 41, y - 41, 51, 42, "#111827", "#090d16", 3);
  rect(x + 46, y - 36, 41, 29, active ? (active.status === "error" ? "#ff6472" : accent) : "#29334a");
  if (active) {
    for (let i = 0; i < 5; i += 1) rect(x + 50 + i * 7, y - 30 + (i % 2) * 5, 4, 3, "#e9fff6");
  }
  rect(x + 61, y + 1, 12, 8, "#263149");
  rect(x + 45, y + 23, 42, 12, "#c69a65", "#32231f", 1);
  rect(x + 103, y + 18, 12, 15, "#e5dfc7", "#2a2630", 1);
  text(label, x + 66, y + 83, "#a9b6cc", 9, "center");
}

function drawMeeting() {
  rect(540, 431, 170, 80, "#86604d", "#101622", 4);
  rect(555, 443, 140, 12, "#a87a58");
  [[520,445],[520,490],[725,445],[725,490]].forEach(([x,y]) => {
    rect(x, y, 25, 31, "#35425b", "#101622", 2);
    rect(x + 4, y + 4, 17, 8, "#53647c");
  });
  rect(603, 457, 45, 29, "#e8ddc2", "#40382f", 1);
  line(609, 465, 640, 465, "#8390a6", 2);
  line(609, 472, 634, 472, "#8390a6", 2);
  text("MEETING", 625, 528, "#8999b4", 9, "center");
}

function drawProjectPod(x, y, label, location, accent) {
  const active = agentStateAt(location);
  rect(x, y, 184, 116, color(accent, active ? .15 : .06), active ? accent : color(accent, .46), active ? 4 : 2);
  rect(x + 14, y + 63, 156, 36, "#7f5743", "#111827", 3);
  rect(x + 65, y + 29, 54, 36, "#111827", "#090d16", 3);
  rect(x + 71, y + 35, 42, 24, active ? accent : "#29334a");
  text(label, x + 92, y + 15, active ? "#f4d080" : "#91a0b4", 9, "center");
  if (active) text("ACTIVE WORKSPACE", x + 92, y + 110, accent, 7, "center");
}

function drawLounge(theme) {
  rect(50, 440, 185, 76, "#513d55", "#111827", 4);
  rect(63, 421, 159, 40, "#73566f", "#111827", 3);
  rect(71, 431, 67, 28, "#8d6a84");
  rect(147, 431, 67, 28, "#8d6a84");
  rect(89, 520, 108, 45, "#7e5945", "#111827", 3);
  rect(107, 530, 72, 12, "#a17654");
  rect(131, 519, 18, 12, "#d9d0bc", "#2b2630", 1);
  drawPlant(264, 470, theme);
  text("LOUNGE", 142, 583, "#8291aa", 9, "center");
}

function drawPlant(x, y, theme) {
  rect(x - 15, y + 24, 31, 29, "#a36b45", "#111827", 2);
  rect(x - 19, y + 18, 39, 8, "#c98756", "#111827", 2);
  const leaf = theme.key === "night" ? "#4d9367" : "#69b879";
  rect(x - 4, y - 22, 8, 42, "#396d51");
  rect(x - 23, y - 12, 21, 12, leaf, "#173b2b", 1);
  rect(x + 2, y - 21, 24, 13, leaf, "#173b2b", 1);
  rect(x - 17, y + 2, 18, 12, "#5ca76e", "#173b2b", 1);
  rect(x + 3, y - 2, 18, 12, "#5ca76e", "#173b2b", 1);
}

function drawLibrary() {
  rect(855, 414, 121, 110, "#563e36", "#111827", 3);
  for (let shelf = 0; shelf < 3; shelf += 1) {
    rect(862, 423 + shelf * 31, 107, 5, "#a36f4d");
    for (let i = 0; i < 9; i += 1) {
      const colors = ["#dc6e6e", "#e3bd68", "#6fa8dc", "#8bc98b", "#b18ad5"];
      const h = 17 + ((i + shelf) % 3) * 3;
      rect(865 + i * 11, 429 + shelf * 31, 8, h, colors[(i + shelf) % colors.length], "#252536", 1);
    }
  }
  text("ARCHIVE", 916, 541, "#8999b4", 9, "center");
}

function drawServerRoom(active) {
  rect(1044, 407, 190, 139, "#1d273a", "#0a0f18", 4);
  for (let rack = 0; rack < 3; rack += 1) {
    const x = 1058 + rack * 56;
    rect(x, 420, 44, 105, "#111827", "#4b5a71", 2);
    for (let row = 0; row < 5; row += 1) {
      rect(x + 5, 428 + row * 18, 34, 12, "#26334a", "#0a101b", 1);
      rect(x + 9, 432 + row * 18, 4, 4, active ? "#65e6a7" : "#506079");
      rect(x + 16, 432 + row * 18, 3, 4, row % 3 === 0 ? "#efbd61" : "#44526a");
    }
  }
  text("SYSTEM", 1139, 560, "#8999b4", 9, "center");
}

function drawDecor(theme) {
  drawPlant(37, 210, theme);
  drawPlant(1006, 294, theme);
  rect(43, 610, 100, 67, "#1c2639", "#111827", 3);
  rect(52, 621, 82, 39, theme.key === "night" ? "#18203b" : "#4f7994", "#0b101a", 2);
  text("BUILD", 93, 643, theme.light, 10, "center");
  text("BOARD", 93, 655, "#9fb0c7", 8, "center");
  rect(1168, 600, 45, 68, "#d7dce2", "#111827", 3);
  rect(1176, 609, 29, 23, "#79a7c0", "#2e4455", 2);
  rect(1181, 642, 19, 18, "#b7d8e2", "#2d4655", 1);
  rect(613, 675, 55, 14, "#c49057", "#111827", 2);
  text("ENTRANCE", 640, 710, "#7787a2", 8, "center");
}

// High-density office renderer.  The scene is built from integer-aligned blocks so
// it stays crisp at every native-window size without relying on blurry bitmap scaling.
function drawPixelSkyline(theme) {
  const gradient = ctx.createLinearGradient(0, 0, 0, 205);
  gradient.addColorStop(0, theme.sky);
  gradient.addColorStop(.72, theme.high);
  gradient.addColorStop(1, theme.window);
  rect(0, 0, 1280, 205, gradient);

  if (theme.key === "night") {
    for (let i = 0; i < 48; i += 1) {
      const sx = (i * 149 + 31) % 1260;
      const sy = (i * 47 + 15) % 105;
      const size = i % 8 === 0 ? 3 : 2;
      rect(sx, sy, size, size, i % 5 ? "#cbd8ff" : "#f5d782");
    }
    rect(1124, 25, 35, 35, "#f4dfa0");
    rect(1111, 14, 31, 38, theme.sky);
  } else {
    const sunX = theme.key === "dawn" ? 152 : theme.key === "sunset" ? 1080 : 1160;
    rect(sunX, 30, 38, 38, theme.key === "sunset" ? "#ffb36b" : "#fff0a8");
    rect(sunX + 7, 23, 24, 52, color("#fff0b0", .16));
    rect(sunX - 7, 37, 52, 24, color("#fff0b0", .16));
  }

  const buildings = [
    [0, 91, 80, 78, 0], [66, 68, 94, 101, 1], [146, 102, 72, 67, 2],
    [205, 80, 108, 89, 3], [298, 46, 64, 123, 4], [350, 73, 112, 96, 5],
    [449, 94, 76, 75, 6], [513, 57, 96, 112, 7], [597, 83, 102, 86, 8],
    [686, 43, 76, 126, 9], [748, 69, 107, 100, 10], [842, 91, 67, 78, 11],
    [897, 55, 118, 114, 12], [1001, 78, 88, 91, 13], [1078, 48, 70, 121, 14],
    [1137, 87, 94, 82, 15], [1217, 61, 63, 108, 16],
  ];
  buildings.forEach(([x, y, w, h, index]) => {
    const nightFill = index % 3 === 0 ? "#20273c" : index % 3 === 1 ? "#262c43" : "#1b2338";
    const dayFill = index % 3 === 0 ? "#445d70" : index % 3 === 1 ? "#536d79" : "#3d5669";
    rect(x, y, w, h, theme.key === "day" ? dayFill : nightFill);
    rect(x + 5, y + 6, w - 10, 4, color("#d9e5ee", .08));
    if (index % 4 === 0) {
      rect(x + Math.floor(w * .35), y - 10, Math.floor(w * .3), 10, theme.key === "day" ? "#3b5364" : "#1a2033");
      line(x + w / 2, y - 10, x + w / 2, y - 24, color("#d9e5ee", .35), 2);
    }
    for (let wy = y + 17; wy < 163; wy += 18) {
      for (let wx = x + 11; wx < x + w - 7; wx += 17) {
        const lit = (index * 7 + wx + wy) % 6 < 3;
        rect(wx, wy, 5, 7, theme.key === "day" ? color("#c7e1e4", .32) : lit ? "#e8c36c" : "#313a54");
      }
    }
  });

  // Rooftop ledge and the thick office wall visible in the reference.
  rect(0, 166, 1280, 8, "#111827");
  rect(0, 174, 1280, 31, theme.key === "night" ? "#34405d" : "#526681");
  rect(0, 177, 1280, 5, color("#a6b4c8", .28));
  rect(0, 198, 1280, 7, "#1a2439");
  for (let x = 18; x < 1280; x += 160) rect(x, 184, 118, 3, color("#c8d3e3", .13));
}

function drawPixelFloor(theme) {
  const base = theme.key === "night" ? "#2b3653" : "#40516f";
  rect(0, 205, 1280, 515, base);
  const tileA = theme.key === "night" ? "#2e3a58" : "#455775";
  const tileB = theme.key === "night" ? "#303d5c" : "#485a79";
  for (let row = 0, y = 205; y < 720; row += 1, y += 32) {
    for (let col = 0, x = row % 2 ? -24 : 0; x < 1280; col += 1, x += 48) {
      rect(x, y, 48, 32, (row + col) % 2 ? tileA : tileB);
      line(x, y + 31, x + 48, y + 31, color("#111827", .18), 1);
      line(x + 47, y, x + 47, y + 32, color("#93a4bc", .07), 1);
    }
  }
  rect(0, 205, 1280, 6, color("#bac5d5", .18));
  rect(13, 216, 1254, 490, "transparent", "#1a2337", 5);

  // Rugs give each cluster a readable room inside the open floor.
  rect(56, 230, 1050, 132, color("#14213a", .13), color("#8190aa", .13), 2);
  rect(385, 376, 420, 92, theme.key === "night" ? "#29304d" : "#3b4969", "#65738d", 2);
  for (let x = 398; x < 797; x += 24) line(x, 380, x, 464, color("#b8c3d5", .055), 1);
  for (let y = 388; y < 462; y += 22) line(390, y, 800, y, color("#b8c3d5", .055), 1);
  rect(400, 464, 684, 146, color("#202943", .16), color("#91a2bd", .13), 2);
}

function drawPixelChair(x, y, accent = "#566781") {
  rect(x + 5, y + 9, 34, 24, "#1b2437", "#0e1421", 3);
  rect(x + 9, y + 12, 26, 9, accent);
  rect(x + 2, y + 31, 40, 9, "#202b40", "#0e1421", 2);
  rect(x + 18, y + 40, 7, 15, "#172034");
  line(x + 8, y + 55, x + 36, y + 55, "#111827", 3);
  rect(x + 6, y + 53, 7, 5, "#0c111b");
  rect(x + 32, y + 53, 7, 5, "#0c111b");
}

function drawPixelMonitor(x, y, accent, active) {
  rect(x, y, 58, 43, "#111827", "#080c14", 3);
  rect(x + 6, y + 6, 46, 29, active ? color(accent, .82) : "#202c43");
  if (active) {
    rect(x + 10, y + 11, 27, 3, "#d9fff2");
    rect(x + 10, y + 18, 36, 3, color("#ffffff", .55));
    rect(x + 10, y + 25, 18, 3, color("#ffffff", .42));
    rect(x + 31, y + 25, 14, 3, color("#151d31", .55));
  } else {
    rect(x + 11, y + 12, 30, 2, "#2c3a54");
  }
  rect(x + 25, y + 43, 8, 10, "#202a3d");
  rect(x + 16, y + 51, 26, 5, "#131a29");
}

function drawPixelDesk(x, y, label, location, accent, options = {}) {
  const active = agentStateAt(location);
  const width = options.width || 156;
  if (active) {
    rect(x - 8, y - 73, width + 16, 140, color(accent, .12), color(accent, .72), 3);
    rect(x - 1, y - 66, width + 2, 4, color(accent, .74));
  }
  rect(x + 12, y + 58, width - 18, 17, color("#111827", .3));
  drawPixelChair(x + width / 2 - 22, y - 32, color(accent, .56));

  // Desk shell, top bevel, drawers and feet.
  rect(x, y, width, 54, "#704c3e", "#111827", 3);
  rect(x + 5, y + 5, width - 10, 11, "#a87553");
  rect(x + 8, y + 17, width - 16, 28, "#835945");
  rect(x + 11, y + 21, 44, 19, "#7a513f", "#4a302b", 1);
  rect(x + 15, y + 25, 36, 3, "#b17d59");
  rect(x + 26, y + 32, 14, 3, "#493028");
  rect(x + 7, y + 52, 12, 28, "#51372f", "#111827", 2);
  rect(x + width - 19, y + 52, 12, 28, "#51372f", "#111827", 2);

  drawPixelMonitor(x + Math.floor(width / 2) - 29, y - 48, accent, Boolean(active));
  rect(x + 53, y + 25, 52, 10, "#c79665", "#3c2c28", 1);
  for (let k = 0; k < 6; k += 1) rect(x + 58 + k * 7, y + 28, 4, 2, "#71523f");
  // Mug, paper stack, desk lamp and a tiny name plate.
  rect(x + width - 29, y + 21, 12, 15, "#e9e1cd", "#272332", 1);
  rect(x + width - 17, y + 24, 5, 8, "transparent", "#e9e1cd", 2);
  rect(x + 18, y + 18, 25, 16, "#d8d0bb", "#4b4037", 1);
  line(x + 21, y + 23, x + 39, y + 23, "#8792a2", 1);
  line(x + 21, y + 28, x + 35, y + 28, "#8792a2", 1);
  if (options.lamp) {
    line(x + width - 45, y - 4, x + width - 35, y + 19, "#283448", 4);
    rect(x + width - 55, y - 9, 25, 10, active ? accent : "#55647a", "#111827", 2);
    if (active) rect(x + width - 52, y + 1, 21, 14, color(accent, .12));
  }
  rect(x + width / 2 - 38, y + 59, 76, 16, "#1b2435", "#111827", 2);
  text(label, x + width / 2, y + 71, active ? "#f4d187" : "#9bacbf", 8, "center");
}

function drawPixelProjectPod(x, y, label, location, accent) {
  const active = agentStateAt(location);
  const podFrame = "#63e58c";
  rect(x + 7, y + 10, 194, 119, color("#0a111d", .28));
  rect(x, y, 194, 119, color("#15372e", active ? .48 : .22), active ? podFrame : color(podFrame, .72), active ? 5 : 3);
  rect(x + 6, y + 6, 182, 6, color(podFrame, active ? .86 : .42));
  rect(x + 31, y + 15, 132, 16, "#111827", "#243247", 1);
  text(label, x + 97, y + 26, active ? "#f4d187" : "#b9c8d7", 8, "center");
  drawPixelChair(x + 77, y + 30, color(accent, .52));
  rect(x + 13, y + 69, 168, 38, "#79513f", "#111827", 3);
  rect(x + 19, y + 75, 156, 8, "#a36f50");
  drawPixelMonitor(x + 68, y + 29, accent, Boolean(active));
  rect(x + 24, y + 88, 38, 10, "#c99a68", "#3b2b28", 1);
  rect(x + 145, y + 84, 17, 14, "#f0d06f", "#4b3b26", 1);
  rect(x + 21, y + 107, 11, 11, "#51372f");
  rect(x + 162, y + 107, 11, 11, "#51372f");
  line(x + 97, y + 107, x + 97, y + 118, color(podFrame, .52), 2);
  text(active ? "SUMMONED" : "STANDBY", x + 97, y + 116, active ? podFrame : "#638879", 7, "center");
}

function drawPixelCollaborationHub() {
  rect(405, 448, 286, 79, "#171e2d", "#0b101a", 4);
  rect(417, 457, 262, 13, "#2b3549");
  for (let i = 0; i < 3; i += 1) {
    const x = 426 + i * 82;
    drawPixelMonitor(x, 409, ["#69d99f", "#65bdf0", "#c8a2ff"][i], i === 1);
    rect(x + 8, 477, 41, 12, "#c18d62", "#3a2b27", 1);
    rect(x + 18, 499, 20, 10, i === 1 ? "#e6d574" : "#506078", "#1a2130", 1);
  }
  rect(422, 517, 13, 25, "#101722");
  rect(661, 517, 13, 25, "#101722");
  text("LOCAL QA · COLLABORATION", 548, 524, "#7e90aa", 7, "center");
}

function drawPixelExecutiveZone() {
  rect(548, 340, 205, 100, color("#101827", .28), color("#f4c95d", .18), 2);
  rect(567, 354, 167, 46, "#182033", "#0b101a", 3);
  rect(577, 364, 147, 8, "#2f3a50");
  rect(592, 380, 42, 12, "#bd8b62", "#3a2b27", 1);
  rect(665, 380, 42, 12, "#bd8b62", "#3a2b27", 1);
  rect(635, 399, 30, 13, "#1d283a", "#0d1420", 2);
  text("MASTER / STAFF", 650, 432, "#bca15f", 7, "center");
}

function drawPixelLounge(theme) {
  rect(28, 542, 265, 118, color("#172035", .22), color("#8594aa", .13), 2);
  rect(43, 556, 153, 71, "#4e394d", "#111827", 4);
  rect(53, 535, 133, 39, "#6b4d66", "#111827", 3);
  rect(59, 544, 56, 28, "#84627d");
  rect(124, 544, 56, 28, "#795873");
  rect(39, 570, 17, 49, "#5d4358", "#111827", 2);
  rect(183, 570, 17, 49, "#5d4358", "#111827", 2);
  rect(67, 626, 11, 19, "#292034");
  rect(164, 626, 11, 19, "#292034");
  rect(211, 582, 66, 43, "#79513f", "#111827", 3);
  rect(218, 589, 52, 8, "#a67150");
  rect(231, 598, 20, 14, "#e5dcc8", "#3c3532", 1);
  line(234, 603, 248, 603, "#7a8596", 1);
  rect(223, 624, 8, 17, "#4a332d");
  rect(258, 624, 8, 17, "#4a332d");
  drawPlant(304, 579, theme);
  text("LOUNGE", 144, 651, "#7e8fa7", 8, "center");
}

function drawPixelArchive() {
  rect(1040, 334, 119, 145, "#513a34", "#111827", 4);
  rect(1048, 342, 103, 128, "#67463a", "#211927", 2);
  const bookColors = ["#d86872", "#e0b861", "#69a3ce", "#72bd8b", "#a984ce", "#e1875d"];
  for (let shelf = 0; shelf < 4; shelf += 1) {
    rect(1052, 350 + shelf * 29, 95, 5, "#aa7652");
    for (let i = 0; i < 10; i += 1) {
      const h = 14 + ((i + shelf * 2) % 4) * 3;
      rect(1055 + i * 9, 356 + shelf * 29, 7, h, bookColors[(i + shelf) % bookColors.length], "#282333", 1);
    }
  }
  rect(1073, 479, 52, 15, "#172033", "#111827", 2);
  text("ARCHIVE", 1099, 490, "#94a2b7", 7, "center");
}

function drawPixelServerBank(active) {
  rect(1168, 330, 96, 209, "#182235", "#090e17", 4);
  for (let rack = 0; rack < 2; rack += 1) {
    const x = 1178 + rack * 39;
    rect(x, 342, 32, 181, "#101725", "#46546b", 2);
    for (let row = 0; row < 8; row += 1) {
      rect(x + 4, 349 + row * 20, 24, 13, "#253148", "#070b12", 1);
      rect(x + 7, 353 + row * 20, 3, 3, active ? "#62e4a6" : "#53637b");
      rect(x + 13, 353 + row * 20, 3, 3, row % 3 === 0 ? "#edbd65" : "#45536a");
      rect(x + 19, 353 + row * 20, 6, 3, "#121b2a");
    }
  }
  text("SYSTEM", 1216, 533, "#8d9db3", 7, "center");
}

function drawPixelDecor(theme) {
  // Filing drawers and pinboard make the back wall feel inhabited.
  rect(22, 266, 50, 97, "#263249", "#111827", 3);
  for (let i = 0; i < 3; i += 1) {
    rect(29, 275 + i * 28, 36, 20, "#55637a", "#1b2434", 1);
    rect(42, 282 + i * 28, 10, 3, "#1b2434");
  }
  drawPlant(64, 219, theme);
  rect(1181, 218, 67, 83, "#1c2638", "#111827", 3);
  rect(1189, 226, 51, 55, theme.key === "night" ? "#1d2948" : "#557a91", "#0d1420", 2);
  rect(1197, 235, 17, 12, "#e6bf65");
  rect(1218, 235, 14, 22, "#6fbb8b");
  rect(1197, 253, 14, 19, "#d96e76");
  text("OPS", 1215, 294, "#8494ab", 7, "center");

  // Water cooler, recycle bin and supply boxes.
  rect(1190, 573, 46, 82, "#d3d9df", "#111827", 3);
  rect(1198, 579, 30, 30, "#77a9c3", "#2b4353", 2);
  rect(1203, 616, 20, 28, "#b9d7df", "#344d5c", 1);
  rect(1210, 649, 6, 6, "#d5656d");
  rect(1137, 614, 36, 43, "#2c745d", "#111827", 2);
  rect(1143, 621, 24, 4, "#74c394");
  rect(341, 645, 58, 35, "#8d6548", "#111827", 2);
  line(370, 645, 370, 680, "#5f422f", 2);
  rect(349, 653, 19, 4, "#d0a66b");

  // Floor cables, small lights and central entrance.
  line(1113, 493, 1113, 551, color("#111827", .72), 3);
  line(1113, 551, 1168, 551, color("#111827", .72), 3);
  for (let i = 0; i < 5; i += 1) rect(1107 + i * 11, 548, 5, 5, i === 2 ? "#64dc9e" : "#334159");
  rect(593, 660, 80, 42, "#1c273b", "#0e1421", 4);
  rect(603, 669, 60, 26, "#795640", "#3b2926", 2);
  rect(630, 671, 5, 21, "#d3ad67");
  rect(625, 682, 7, 4, "#202839");
  rect(572, 704, 122, 9, "#223048", "#101623", 2);
  text("ENTRANCE", 633, 718, "#8495ac", 7, "center");
}

function ensureActor(agent, index) {
  const state = office.states.get(agent.id) || { status: "idle", location: agent.home };
  const home = homes[state.location] || homes[agent.home] || [130 + index * 100, 620];
  let actor = office.actors.get(agent.id);
  if (!actor) {
    const startsAtDesk = agent.residency === "resident";
    actor = {
      x: startsAtDesk ? home[0] : 625 + (index - 3) * 16,
      y: startsAtDesk ? home[1] : 684,
      tx: home[0], ty: home[1],
      facing: index % 2 ? -1 : 1,
      step: index * .7,
      status: state.status || "idle",
      location: state.location || agent.home,
      bubble: "",
      bubbleUntil: 0,
      lastEventId: 0,
      route: [],
      departUntil: 0,
    };
    office.actors.set(agent.id, actor);
  }
  return actor;
}

function updateActors() {
  const now = Date.now();
  visibleAgents().forEach((agent, index) => {
    const state = office.states.get(agent.id) || { status: "idle", location: agent.home };
    const actor = ensureActor(agent, index);
    actor.status = state.status || "idle";
    actor.lastMessage = state.last_message || "";
    if (!actor.route?.length && (actor.status !== "idle" || actor.location !== state.location)) {
      const target = homes[state.location] || homes[agent.home];
      actor.tx = target[0]; actor.ty = target[1]; actor.location = state.location;
    }
    const dx = actor.tx - actor.x;
    const dy = actor.ty - actor.y;
    const distance = Math.hypot(dx, dy);
    if (distance > 2) {
      const speed = actor.status === "walking" ? 3.4 : 2.4;
      actor.x += (dx / distance) * Math.min(speed, distance);
      actor.y += (dy / distance) * Math.min(speed, distance);
      actor.facing = dx < -1 ? -1 : dx > 1 ? 1 : actor.facing;
      actor.step += .22;
    } else {
      if (actor.route?.length) {
        const next = actor.route.shift();
        actor.tx = next.x;
        actor.ty = next.y;
        actor.location = next.location;
      }
      actor.step += actor.status === "working" ? .07 : .025;
    }
    if (actor.bubbleUntil < now) actor.bubble = "";
  });
}

function drawCharacter(agent, actor, index) {
  const moving = Math.hypot(actor.tx - actor.x, actor.ty - actor.y) > 3;
  const bob = moving ? Math.round(Math.sin(actor.step) * 3) : actor.status === "working" ? Math.round(Math.sin(actor.step) * 1.2) : 0;
  const x = Math.round(actor.x);
  const y = Math.round(actor.y + bob);
  const selected = office.selectedAgentId === agent.id;
  const kind = agentKind(agent);
  const look = characterLooks[kind] || characterLooks[agent.id] || characterLooks.chief;
  const outline = "#101522";
  const swing = moving ? Math.round(Math.sin(actor.step) * 5) : 0;
  const legSwing = moving ? Math.round(Math.sin(actor.step) * 4) : 0;

  if (selected) {
    rect(x - 30, y + 31, 60, 8, color(agent.color, .26));
    rect(x - 23, y + 34, 46, 3, agent.color);
  }

  // Ground shadow and shoes.
  rect(x - 23, y + 31, 46, 7, color("#080d16", .55));
  rect(x - 15 + legSwing, y + 25, 13, 8, "#111725", outline, 2);
  rect(x + 2 - legSwing, y + 25, 13, 8, "#111725", outline, 2);

  // Legs and trouser highlight.
  rect(x - 14 + legSwing, y + 8, 12, 20, look.pants, outline, 2);
  rect(x + 2 - legSwing, y + 8, 12, 20, look.pants, outline, 2);
  rect(x - 10 + legSwing, y + 11, 3, 12, color("#ffffff", .09));
  rect(x + 5 - legSwing, y + 11, 3, 12, color("#ffffff", .09));

  // Arms sit behind the jacket. Hands move independently while walking.
  rect(x - 23, y - 13 + swing, 9, 25, look.jacket, outline, 2);
  rect(x + 14, y - 13 - swing, 9, 25, look.jacket, outline, 2);
  rect(x - 22, y + 7 + swing, 7, 8, look.skin, outline, 1);
  rect(x + 15, y + 7 - swing, 7, 8, look.skin, outline, 1);

  // Jacket, lapels, shirt and role-specific accent/tie.
  rect(x - 17, y - 18, 34, 32, look.jacket, outline, 2);
  rect(x - 12, y - 15, 24, 11, look.shirt);
  rect(x - 11, y - 14, 8, 11, color(look.jacket, .7));
  rect(x + 3, y - 14, 8, 11, color(look.jacket, .7));
  rect(x - 2, y - 13, 5, 15, look.accent);
  rect(x - 5, y + 4, 11, 3, color("#ffffff", .16));
  rect(x + 10, y + 2, 5, 8, "#e7ddc8", "#253047", 1);

  // Neck, ears and head.
  rect(x - 6, y - 24, 12, 8, look.skin, outline, 1);
  rect(x - 18, y - 45, 4, 14, look.skin, outline, 1);
  rect(x + 14, y - 45, 4, 14, look.skin, outline, 1);
  rect(x - 16, y - 51, 32, 31, look.skin, outline, 2);
  rect(x - 12, y - 47, 24, 3, color("#ffffff", .12));

  // Hair silhouettes are deliberately different per permanent role.
  if (look.style === "bob") {
    rect(x - 18, y - 55, 36, 11, look.hair, outline, 2);
    rect(x - 18, y - 48, 7, 24, look.hair, outline, 1);
    rect(x + 11, y - 48, 7, 24, look.hair, outline, 1);
  } else if (look.style === "wave") {
    rect(x - 17, y - 56, 34, 12, look.hair, outline, 2);
    rect(x - 18, y - 49, 8, 11, look.hair);
    rect(x - 11, y - 58, 11, 6, color(look.hair, .94));
    rect(x + 3, y - 57, 10, 5, color("#ffffff", .08));
  } else if (look.style === "side") {
    rect(x - 17, y - 56, 34, 12, look.hair, outline, 2);
    rect(x - 18, y - 49, 8, 14, look.hair);
    rect(x - 6, y - 52, 23, 6, look.hair);
    rect(x + 8, y - 53, 6, 3, color("#ffffff", .1));
  } else if (look.style === "part") {
    rect(x - 17, y - 56, 34, 11, look.hair, outline, 2);
    rect(x - 18, y - 49, 7, 13, look.hair);
    rect(x + 1, y - 54, 16, 7, look.hair);
    rect(x, y - 54, 2, 7, color("#ffffff", .15));
  } else {
    rect(x - 17, y - 55, 34, 11, look.hair, outline, 2);
    rect(x - 18, y - 48, 7, 10, look.hair);
    rect(x + 11, y - 48, 7, 7, look.hair);
  }

  // Eyes, brows, nose and a two-pixel expression.
  rect(x - 10, y - 40, 6, 3, color(look.hair, .7));
  rect(x + 4, y - 40, 6, 3, color(look.hair, .7));
  rect(x - 8, y - 36, 3, 4, "#202536");
  rect(x + 6, y - 36, 3, 4, "#202536");
  rect(x - 1, y - 32, 3, 3, color("#b96f5e", .75));
  rect(x - 5, y - 27, 10, 2, actor.status === "error" ? "#874452" : "#a65f5b");
  rect(x - 13, y - 31, 3, 2, color("#e97c79", .35));
  rect(x + 10, y - 31, 3, 2, color("#e97c79", .35));

  // Working/waiting indicator is a tiny screen, not a floating abstract square.
  if (["working", "error", "waiting", "parked"].includes(actor.status)) {
    const signal = actor.status === "error" ? "#ff6572" : ["waiting", "parked"].includes(actor.status) ? "#f0c46b" : "#65e6a7";
    rect(x + 22, y - 56, 18, 15, "#111827", "#080d16", 2);
    rect(x + 26, y - 52, 10, 7, signal);
    rect(x + 29, y - 48, 4, 2, "#ecfff7");
  }

  const shortName = agent.name.length > 14 ? `${agent.name.slice(0, 13)}…` : agent.name;
  ctx.font = "bold 8px OfficeMono, monospace";
  const plateWidth = Math.max(54, Math.min(116, ctx.measureText(shortName).width + 16));
  rect(x - plateWidth / 2 + 2, y + 44, plateWidth, 17, color("#05080e", .55));
  rect(x - plateWidth / 2, y + 42, plateWidth, 17, "#101622dc", "#2f3b50", 1);
  rect(x - plateWidth / 2, y + 42, 4, 17, agent.color);
  text(shortName, x + 2, y + 54, selected ? agent.color : "#e1e8f2", 8, "center");
  text(actor.status.toUpperCase(), x, y + 68, actor.status === "idle" ? "#8291a7" : "#78ddae", 6, "center", "normal");
  if (actor.bubble) {
    drawBubble(actor.bubble, x, y - 64, agent.color);
  } else {
    const label = actor.status === "idle" ? idleActivities[kind] : actor.lastMessage;
    if (label) drawStatusTag(label, x, y - 67, agent.color);
  }
}

function drawWorkerCharacter(agent, actor) {
  const moving = Math.hypot(actor.tx - actor.x, actor.ty - actor.y) > 3;
  const bob = moving ? Math.round(Math.sin(actor.step) * 2) : 0;
  const x = Math.round(actor.x);
  const y = Math.round(actor.y + bob);
  const kind = agentKind(agent);
  const look = characterLooks[kind] || characterLooks.codex_worker;
  const selected = office.selectedAgentId === agent.id;
  if (selected) rect(x - 18, y + 16, 36, 5, color(agent.color, .38));
  rect(x - 13, y + 15, 26, 5, color("#070b12", .55));
  rect(x - 9, y + 8, 7, 9, look.pants, "#101522", 1);
  rect(x + 2, y + 8, 7, 9, look.pants, "#101522", 1);
  rect(x - 12, y - 7, 24, 17, look.jacket, "#101522", 2);
  rect(x - 5, y - 6, 10, 7, look.shirt);
  rect(x - 2, y - 5, 4, 9, look.accent);
  rect(x - 10, y - 24, 20, 18, look.skin, "#101522", 2);
  rect(x - 11, y - 28, 22, 7, look.hair, "#101522", 1);
  rect(x - 6, y - 18, 2, 3, "#202536");
  rect(x + 4, y - 18, 2, 3, "#202536");
  rect(x - 3, y - 12, 6, 2, "#a65f5b");
  rect(x + 12, y - 26, 10, 9, "#111827", "#080d16", 1);
  rect(x + 15, y - 23, 4, 3, actor.status === "error" ? "#ff6572" : "#65e6a7");
  const shortName = agent.name.replace("Codex Worker ", "W").replace("Dispatch Bot", "BOT");
  ctx.font = "bold 7px OfficeMono, monospace";
  const width = Math.max(30, ctx.measureText(shortName).width + 10);
  rect(x - width / 2, y + 23, width, 13, "#101622dc", "#2f3b50", 1);
  text(shortName, x, y + 32, agent.color, 7, "center");
  if (actor.bubble) drawBubble(actor.bubble, x, y - 31, agent.color);
  else if (actor.lastMessage) drawStatusTag(actor.lastMessage, x, y - 36, agent.color);
}

function splitBubble(value, max = 25) {
  const source = String(value).replace(/\s+/g, " ").trim();
  if (source.length <= max) return [source];
  let cut = max;
  for (let i = max; i > Math.floor(max * .55); i -= 1) {
    if (source[i] === " ") { cut = i; break; }
  }
  const first = source.slice(0, cut).trim();
  let second = source.slice(cut).trim();
  if (second.length > max) second = `${second.slice(0, max - 1)}…`;
  return [first, second];
}

function drawBubble(message, x, y, accent) {
  const lines = splitBubble(message);
  ctx.font = "bold 9px OfficeMono, monospace";
  const width = Math.min(224, Math.max(86, ...lines.map((item) => ctx.measureText(item).width + 22)));
  const height = 18 + lines.length * 13;
  const bx = Math.max(8, Math.min(1272 - width, x - width / 2));
  const by = Math.max(8, y - height);
  rect(bx + 3, by + 3, width, height, "#080d16aa");
  rect(bx, by, width, height, "#f6f0df", "#111827", 2);
  rect(bx, by, 4, height, accent);
  rect(Math.max(bx + 14, Math.min(bx + width - 22, x - 5)), by + height - 1, 12, 8, "#f6f0df", "#111827", 1);
  lines.forEach((item, i) => text(item, bx + 12, by + 16 + i * 13, "#202839", 9, "left"));
}

function drawStatusTag(message, x, y, accent) {
  const source = String(message).replace(/\s+/g, " ").trim();
  const clipped = source.length > 20 ? `${source.slice(0, 19)}…` : source;
  ctx.font = "bold 7px OfficeMono, monospace";
  const width = Math.max(68, Math.min(164, ctx.measureText(clipped).width + 18));
  const bx = Math.max(6, Math.min(1274 - width, x - width / 2));
  rect(bx + 2, y + 2, width, 18, "#05070a77");
  rect(bx, y, width, 18, "#f2eee4e8", "#242938", 1);
  rect(bx, y, 3, 18, accent);
  text(clipped, bx + width / 2 + 1, y + 12, "#202737", 7, "center");
}

let lastCanvasFrame = 0;
function drawOffice(frameTime = performance.now()) {
  if (frameTime - lastCanvasFrame < 1000 / 30) {
    requestAnimationFrame(drawOffice);
    return;
  }
  lastCanvasFrame = frameTime;
  beginCanvasFrame();
  const theme = themeForNow();
  drawPixelSkyline(theme);
  drawPixelFloor(theme);
  drawPixelDesk(74, 285, "FINANCE MANAGER", "finance-desk", "#70d49b", { lamp: true, width: 182 });
  drawPixelDesk(334, 300, "SYS ENGINEER", "server-room", "#6ee7d8", { lamp: true, width: 182 });
  drawPixelDesk(559, 285, "MASTER STAFF", "chief-desk", "#f4c95d", { lamp: true, width: 182 });
  drawPixelDesk(794, 300, "PM", "pm-desk", "#65bdf0", { lamp: true, width: 182 });
  drawPixelExecutiveZone();
  drawPixelDesk(220, 480, "AGENTIC NETWORK", "agency-desk", "#ec7692", { lamp: true, width: 172 });
  drawPixelCollaborationHub();
  drawPixelProjectPod(690, 472, "SUBPM 1 · PROJECT", "subpm-pod-1", "#85d6ff");
  drawPixelProjectPod(895, 472, "SUBPM 2 · PROJECT", "subpm-pod-2", "#85d6ff");
  drawPixelProjectPod(690, 592, "SUBPM 3 · PROJECT", "subpm-pod-3", "#85d6ff");
  drawPixelProjectPod(895, 592, "SUBPM 4 · PROJECT", "subpm-pod-4", "#85d6ff");
  drawPixelArchive();
  drawPixelServerBank(Boolean(agentStateAt("server-room")));
  drawPixelLounge(theme);
  drawPixelDecor(theme);
  updateActors();
  const sorted = visibleAgents().map((agent, index) => ({ agent, index, actor: ensureActor(agent, index) })).sort((a, b) => a.actor.y - b.actor.y);
  sorted.forEach(({ agent, actor, index }) => {
    if (["codex_worker", "dispatch_bot"].includes(agentKind(agent))) drawWorkerCharacter(agent, actor, index);
    else drawCharacter(agent, actor, index);
  });
  requestAnimationFrame(drawOffice);
}

function showBubble(agentId, message, seconds = 9) {
  const agent = office.agents.find((item) => item.id === agentId);
  if (!agent) return;
  const actor = ensureActor(agent, office.agents.indexOf(agent));
  actor.bubble = message;
  actor.bubbleUntil = Date.now() + seconds * 1000;
}

function applyEvent(event, animate = true) {
  const current = office.states.get(event.agent_id) || {};
  const metadata = event.metadata || {};
  office.states.set(event.agent_id, {
    ...current,
    agent_id: event.agent_id,
    status: metadata.status || current.status || "working",
    location: metadata.location || current.location || "lobby",
    current_task_id: event.task_id,
    last_message: event.message,
    updated_at: event.created_at,
  });
  const agent = office.agents.find((item) => item.id === event.agent_id);
  let routeSpec = Array.isArray(metadata.route) ? metadata.route : [];
  if (!routeSpec.length && metadata.handoff_to) {
    const target = office.agents.find((item) => item.id === metadata.handoff_to);
    const targetState = target ? office.states.get(target.id) : null;
    const targetLocation = targetState?.location || target?.home;
    const returnLocation = metadata.location || current.location || agent?.home;
    if (targetLocation && returnLocation) routeSpec = [targetLocation, returnLocation];
  }
  if (agent && routeSpec.length) {
    const actor = ensureActor(agent, office.agents.indexOf(agent));
    const points = routeSpec
      .map((location) => ({ location, point: homes[location] }))
      .filter((item) => item.point)
      .map((item) => ({ location: item.location, x: item.point[0], y: item.point[1] }));
    if (points.length) {
      const first = points.shift();
      actor.tx = first.x;
      actor.ty = first.y;
      actor.location = first.location;
      actor.route = points;
    }
    if (metadata.departed) actor.departUntil = Date.now() + 8000;
  }
  if (animate) showBubble(event.agent_id, event.message, Number(metadata.ttl_seconds || 10));
}

function cycleIdleLife() {
  const idle = visibleAgents().filter((agent) => agent.residency === "resident" && (office.states.get(agent.id)?.status || "idle") === "idle");
  if (!idle.length) return;
  const agent = idle[Math.floor(Date.now() / 17000) % idle.length];
  const actor = office.actors.get(agent.id);
  if (!actor) return;
  const active = office.agents.find((item) => ["working", "walking"].includes(office.states.get(item.id)?.status));
  if (active && active.id !== agent.id && Math.floor(Date.now() / 17000) % 3 === 0) {
    const busyActor = office.actors.get(active.id);
    if (busyActor) {
      actor.tx = busyActor.x + (agent.id.charCodeAt(0) % 2 ? 46 : -46);
      actor.ty = busyActor.y + 34;
      showBubble(agent.id, `${active.name}님, 잘 되고 있나요?`, 7);
      return;
    }
  }
  const spot = wanderSpots[(agent.id.charCodeAt(0) + Math.floor(Date.now() / 17000)) % wanderSpots.length];
  actor.tx = spot[0]; actor.ty = spot[1];
  const thoughts = idleThoughts[agent.id] || ["잠깐 둘러보는 중이에요."];
  showBubble(agent.id, thoughts[Math.floor(Date.now() / 17000) % thoughts.length], 8);
}

function element(tag, className, content) {
  const node = document.createElement(tag);
  if (className) node.className = className;
  if (content !== undefined) node.textContent = String(content);
  return node;
}

function formatTime(value) {
  if (!value) return "";
  return new Intl.DateTimeFormat("ko-KR", { hour: "2-digit", minute: "2-digit" }).format(new Date(value));
}

function displayStatus(status) {
  return ({ idle: "호출 대기", parked: "사전 대기", working: "작업 중", walking: "이동 중", waiting: "응답 대기", error: "문제 발생" })[status] || status;
}

const taskStatusLabel = {
  queued: "접수됨",
  planning: "계획 중",
  awaiting_approval: "확정 대기",
  preparing: "작업 준비",
  executing: "구현 중",
  verifying: "검증 중",
  reviewing: "리뷰 중",
  completed: "완료",
  failed: "실패",
  paused: "일시정지",
  quota_wait: "사용량 대기",
};

const taskAssigneeByStatus = {
  queued: "chief",
  awaiting_approval: "chief",
  preparing: "system",
  verifying: "qa",
  completed: "archive",
  failed: "system",
  paused: "chief",
  quota_wait: "system",
};

function assignedAgentForTask(task) {
  const activeStates = [...office.states.values()].filter((state) => state.current_task_id === task.id);
  const wantedKind = task.status === "executing" ? "codex_worker"
    : ["planning", "reviewing"].includes(task.status) ? "subpm" : null;
  if (wantedKind) {
    const matched = activeStates
      .map((state) => office.agents.find((agent) => agent.id === state.agent_id))
      .find((agent) => agentKind(agent) === wantedKind);
    if (matched) return matched.id;
  }
  return taskAssigneeByStatus[task.status] || "chief";
}

const localComponentLabels = {
  qa: "Local QA Runner",
  archive: "Local Archive",
};

const taskPhaseByStatus = {
  queued: "INTAKE",
  planning: "PHASE 1",
  awaiting_approval: "GATE",
  preparing: "SETUP",
  executing: "PHASE 2",
  verifying: "PHASE 3",
  reviewing: "REVIEW",
  completed: "DONE",
  failed: "ERROR",
  paused: "PAUSED",
  quota_wait: "QUOTA",
};

function isToday(value) {
  if (!value) return false;
  const date = new Date(value);
  const now = new Date();
  return date.getFullYear() === now.getFullYear()
    && date.getMonth() === now.getMonth()
    && date.getDate() === now.getDate();
}

function modelCallCount() {
  const kinds = new Set(["agent_spawned", "plan_ready", "implementation_finished", "review_finished", "direct_reply"]);
  return office.events.filter((event) => isToday(event.created_at) && kinds.has(event.kind)).length;
}

function compactTokens(value) {
  const amount = Number(value || 0);
  if (!amount) return "—";
  if (amount >= 1_000_000) return `${(amount / 1_000_000).toFixed(1)}M`;
  if (amount >= 1_000) return `${Math.round(amount / 1_000)}K`;
  return String(amount);
}

function renderUsage() {
  const totals = office.usage?.today || {};
  const measured = Number(totals.calls || 0) > 0;
  ui.metricCost.textContent = measured ? `$${Number(totals.cost_usd || 0).toFixed(2)}` : "$0.00";
  ui.metricCalls.textContent = String(Number(totals.calls || 0));
  ui.metricInput.textContent = compactTokens(totals.input_tokens);
  ui.metricOutput.textContent = compactTokens(totals.output_tokens);
  ui.metricCacheRead.textContent = compactTokens(totals.cache_read_tokens);
  ui.metricCacheWrite.textContent = compactTokens(totals.cache_write_tokens);
  document.querySelectorAll("[data-quota]").forEach((row) => {
    const [provider, windowName] = row.dataset.quota.split(":");
    const snapshot = (office.usage?.quotas || []).find((item) => item.provider === provider && item.window === windowName);
    const meter = row.querySelector("meter");
    const label = row.querySelector("span");
    const reset = row.querySelector("time");
    meter.value = Number(snapshot?.percent_used || 0);
    if (!snapshot) {
      label.textContent = "미연결";
      reset.textContent = "사용량 입력 대기";
      row.style.removeProperty("--recommended");
      return;
    }
    const pace = snapshot.recommended_percent;
    label.textContent = pace == null
      ? `${Number(snapshot.percent_used).toFixed(1)}%`
      : `${Number(snapshot.percent_used).toFixed(1)}% · 권장 ${Number(pace).toFixed(1)}%`;
    reset.textContent = snapshot.reset_at ? `${formatTime(snapshot.reset_at)} 리셋` : snapshot.source;
    row.style.setProperty("--recommended", `${Number(pace || 0)}%`);
  });
}

function renderTop() {
  ui.officeName.textContent = String(office.name || "Agent Office").toUpperCase();
  ui.provider.textContent = office.providerMode.toUpperCase();
  ui.execution.textContent = office.modelExecution ? "MODEL READY" : "MODEL LOCKED";
  ui.execution.className = `connection-chip ${office.modelExecution ? "online" : "locked"}`;
  ui.discord.textContent = office.discordAssumedConnected ? "● DISCORD" : "○ DISCORD";
  ui.discord.className = `connection-chip discord ${office.discordAssumedConnected ? "online" : ""}`;
  const configuredResidents = Number(office.runtime?.configured_residents || office.agents.filter((agent) => agent.residency === "resident").length);
  const activeDynamicAgents = office.agents.filter((agent) => agent.residency !== "resident" && (office.states.get(agent.id)?.status || "idle") !== "idle");
  const activeDynamic = activeDynamicAgents.length;
  const activeWorkers = activeDynamicAgents.filter((agent) => ["codex_worker", "dispatch_bot"].includes(agentKind(agent))).length;
  const maxDynamic = Number(office.runtime?.max_dynamic_agents || office.runtime?.dynamic_capacity || 7);
  const activeSessions = configuredResidents + activeDynamic;
  const sessionCapacity = configuredResidents + maxDynamic;
  const fifteenMinutesAgo = Date.now() - 15 * 60 * 1000;
  const recentWorkerEvents = office.events.filter((event) => new Date(event.created_at).getTime() >= fifteenMinutesAgo && /worker|implementation|verification|review/.test(event.kind)).length;
  const risks = office.tasks.filter((task) => ["failed", "paused", "quota_wait"].includes(task.status)).length
    + [...office.states.values()].filter((state) => state.status === "error").length;
  ui.sessionCount.textContent = String(activeSessions);
  ui.workerCount.textContent = String(activeWorkers);
  ui.workerWindow.textContent = `(15분 ${recentWorkerEvents})`;
  ui.topTaskCount.textContent = String(office.tasks.length);
  ui.topApprovalCount.textContent = String(office.approvals.length);
  ui.riskCount.textContent = String(risks);
  const runtimeLabel = !office.modelExecution
    ? "mock · models locked"
    : office.runtime?.active_jobs
      ? `${office.runtime.active_jobs} model jobs`
      : "resident sessions ready";
  ui.hudSummary.textContent = `${activeSessions}/${sessionCapacity} sessions · ${activeWorkers} workers · ${runtimeLabel}`;
  renderUsage();
  const theme = themeForNow();
  ui.phaseIcon.textContent = theme.icon;
  ui.phaseLabel.textContent = theme.label;
  ui.weatherLabel.textContent = theme.key === "night" ? "맑음 · 야간 조명" : "맑음 · 조명 자동";
}

function renderAgents() {
  ui.agentDock.replaceChildren();
  office.agents.forEach((agent) => {
    const state = office.states.get(agent.id) || { status: "idle", last_message: "업무를 기다리는 중입니다." };
    const card = element("button", "agent-card");
    card.style.setProperty("--agent-color", agent.color);
    card.dataset.status = state.status;
    if (agent.id === office.selectedAgentId) card.classList.add("selected");
    const avatar = element("span", "mini-avatar", roleGlyph[agentKind(agent)] || "A");
    const info = element("span", "");
    info.append(element("strong", "", agent.name), element("small", "", displayStatus(state.status)));
    card.append(avatar, info);
    card.addEventListener("click", () => selectAgent(agent.id));
    ui.agentDock.appendChild(card);
  });
  renderAgentFocus();
}

function renderAgentFocus() {
  const agent = office.agents.find((item) => item.id === office.selectedAgentId);
  if (!agent) return;
  const state = office.states.get(agent.id) || { status: "idle", location: agent.home, last_message: "업무를 기다리는 중입니다." };
  const currentTask = office.tasks.find((task) => task.id === state.current_task_id);
  const recentEvents = office.events.filter((event) => event.agent_id === agent.id && isToday(event.created_at));
  const lastSeen = state.updated_at ? `${formatTime(state.updated_at)} · ${recentEvents.length} events` : "기록 대기";
  const officeTitle = {
    chief: "MASTER STAFF — 총괄/승인/보고",
    finance: "FINANCE — 비용/시장/사용량",
    pm: "PM — 우선순위/배정",
    system: "SYS ENGINEER — 세션/큐/WORKTREE",
    agency: "AGENTIC NETWORK — DISPATCH",
    subpm: "SUBPM — 프로젝트 계획/리뷰",
    codex_worker: "CODEX WORKER — 구현",
    dispatch_bot: "DISPATCH BOT — 조사/파견",
  }[agentKind(agent)] || `AGENT — ${agent.name}`;
  ui.inspectorTitle.textContent = officeTitle;
  ui.agentFocus.className = "agent-focus";
  ui.agentFocus.style.setProperty("--focus-color", agent.color);
  ui.agentFocus.replaceChildren();
  const content = element("div", "");
  content.append(element("h2", "", agent.name), element("p", "agent-role", agent.role));
  content.append(element("p", "", state.last_message || "새 업무를 기다리는 중입니다."));
  const meta = element("div", "focus-meta");
  const sessionInfo = (office.runtime?.agents || []).find((item) => item.id === agent.id);
  const activeJob = (office.runtime?.jobs || []).some((job) => job.agent_id === agent.id);
  const slotState = !office.modelExecution
    ? "잠김"
    : activeJob
      ? "사용 중"
      : agent.residency === "resident" ? "상주 대기" : "필요시 호출";
  [
    ["상태", displayStatus(state.status), `status-${state.status}`],
    ["실행기", agent.engine || "Local", ""],
    ["작업", currentTask?.title || "대기열 없음", ""],
    ["세션", slotState, ""],
    ["모델", sessionInfo?.model || agent.model || "default", ""],
    ["마지막 활동", lastSeen, ""],
  ].forEach(([label, value, className]) => {
    const row = element("div", "focus-row");
    row.append(element("span", "", label), element("b", className, value));
    meta.appendChild(row);
  });
  ui.agentFocus.append(content);
  ui.agentFocus.appendChild(meta);
  ui.selectedStatusDot.style.background = state.status === "error" ? "#ff6f73" : state.status === "idle" ? "#71809a" : "#78e6ae";
}

function renderMessageComposer() {
  const target = office.agents.find((agent) => agent.id === office.messageTargetId)
    || office.agents.find((agent) => agent.id === "system")
    || office.agents[0];
  if (!target) return;
  office.messageTargetId = target.id;
  ui.messageTargetLabel.textContent = target.name;
  ui.agentMessage.placeholder = `${target.name}에게 메시지…`;
}

function selectAgent(agentId) {
  office.selectedAgentId = agentId;
  renderAgents();
  const agent = office.agents.find((item) => item.id === agentId);
  if (agent) showBubble(agentId, `${agent.name}입니다. 무엇을 도와드릴까요?`, 7);
}

function renderProjects() {
  ui.projectCount.textContent = String(office.projects.length);
  ui.projectMiniList.replaceChildren();
  ui.projectList.replaceChildren();
  const selected = ui.taskProject.value;
  ui.taskProject.replaceChildren(new Option("일반 업무 · 계획만", ""));
  office.projects.forEach((project) => ui.taskProject.appendChild(new Option(project.name, project.id)));
  if ([...ui.taskProject.options].some((option) => option.value === selected)) ui.taskProject.value = selected;
  if (!office.projects.length) {
    ui.projectMiniList.appendChild(element("div", "mini-empty", "등록된 프로젝트가 없습니다"));
    ui.projectList.appendChild(element("div", "mini-empty", "PROJECT 메뉴에서 저장소를 등록하세요."));
    return;
  }
  office.projects.slice(0, 4).forEach((project) => {
    const running = office.tasks.filter((task) => task.project_id === project.id && !["completed", "failed"].includes(task.status)).length;
    const mini = element("article", "project-mini");
    const header = element("header", "");
    header.append(element("b", "", project.name), element("span", "", `${running} active`));
    mini.append(header, element("p", "", project.path));
    ui.projectMiniList.appendChild(mini);
    const row = element("article", "project-row");
    row.append(element("strong", "", project.name), element("div", "project-path", project.path), element("div", "task-meta", `base ${project.default_branch} · checks ${project.test_commands.length + project.build_commands.length}`));
    ui.projectList.appendChild(row);
  });
}

function renderModelSettings() {
  if (!ui.modelGroups) return;
  ui.modelGroups.replaceChildren();
  const providers = office.models?.providers || {};
  const providerOrder = ["claude", "codex"];
  providerOrder.forEach((providerId) => {
    const provider = providers[providerId];
    if (!provider) return;
    const agents = office.agents.filter((agent) => agent.provider === providerId);
    const group = element("section", "model-provider-group");
    group.dataset.provider = providerId;
    const heading = element("header", "model-provider-heading");
    const title = element("div", "");
    title.append(
      element("span", "model-provider-led", "●"),
      element("b", "", provider.label || providerId),
    );
    heading.append(title, element("small", "", `${agents.length} agents`));
    group.append(heading, element("p", "model-provider-note", provider.note || ""));

    const rows = element("div", "model-agent-list");
    agents.forEach((agent) => {
      const row = element("article", "model-agent-row");
      row.style.setProperty("--agent-color", agent.color || "#718096");
      const identity = element("div", "model-agent-identity");
      identity.append(
        element("span", "model-agent-glyph", roleGlyph[agentKind(agent)] || "A"),
        element("div", ""),
      );
      identity.lastElementChild.append(
        element("strong", "", agent.name),
        element("small", "", agent.residency === "resident" ? "상주 · 변경 시 대기 세션 재시작" : "호출형 · 다음 업무부터 적용"),
      );

      const control = element("label", "model-select-wrap");
      control.appendChild(element("span", "", "사용 모델"));
      const select = document.createElement("select");
      select.className = "model-select";
      select.dataset.agentId = agent.id;
      const options = [...(provider.models || [])];
      if (!options.some((option) => option.id === agent.model)) {
        options.push({ id: agent.model || "default", label: agent.model || "default", description: "현재 저장된 모델" });
      }
      options.forEach((option) => {
        const item = new Option(option.label || option.id, option.id);
        item.title = option.description || "";
        select.appendChild(item);
      });
      select.value = agent.model || "default";
      const description = element("small", "model-option-description", "");
      const syncDescription = () => {
        const selected = options.find((option) => option.id === select.value);
        description.textContent = selected?.description || "";
      };
      syncDescription();
      select.addEventListener("change", async () => {
        syncDescription();
        await saveAgentModel(agent, select.value, select);
      });
      control.append(select, description);
      row.append(identity, control);
      rows.appendChild(row);
    });
    group.appendChild(rows);
    ui.modelGroups.appendChild(group);
  });
}

async function saveAgentModel(agent, model, select) {
  const previous = agent.model || "default";
  select.disabled = true;
  ui.modelMessage.textContent = `${agent.name} 모델을 변경하는 중…`;
  ui.modelMessage.className = "form-message";
  try {
    const result = await api(`/api/agents/${agent.id}/model`, {
      method: "PATCH",
      body: JSON.stringify({ model }),
    });
    Object.assign(agent, result.agent || { model });
    office.models = result.models || office.models;
    const restartPending = result.changed
      && agent.residency === "resident"
      && result.resident_restarted === false;
    ui.modelMessage.textContent = restartPending
      ? `${agent.name}: 저장됐지만 상주 세션은 다음 서버 시작 때 완전히 적용됩니다.`
      : `${agent.name}: 다음 모델 호출부터 적용됩니다.`;
    ui.modelMessage.className = restartPending ? "form-message error" : "form-message";
    toast(restartPending ? "모델은 저장됐고 상주 세션 재시작만 대기 중입니다." : `${agent.name} 모델을 변경했습니다.`);
    renderAgentFocus();
    renderModelSettings();
  } catch (error) {
    agent.model = previous;
    select.value = previous;
    select.disabled = false;
    ui.modelMessage.textContent = error.message;
    ui.modelMessage.className = "form-message error";
    toast(error.message);
  }
}

function renderTasks() {
  ui.taskCount.textContent = String(office.tasks.length);
  const newestProject = office.projects.find((project) => office.tasks.some((task) => task.project_id === project.id));
  ui.taskBoardTitle.textContent = newestProject ? `${newestProject.name} · 실행 보드` : "전체 프로젝트 · 실행 보드";
  ui.taskMiniList.replaceChildren();
  if (!office.tasks.length) {
    ui.taskMiniList.appendChild(element("div", "mini-empty", "아직 접수된 업무가 없습니다"));
    return;
  }
  office.tasks.slice(0, 12).forEach((task) => {
    const project = office.projects.find((item) => item.id === task.project_id);
    const assigneeId = assignedAgentForTask(task);
    const assignee = office.agents.find((agent) => agent.id === assigneeId);
    const assigneeName = assignee?.name || localComponentLabels[assigneeId] || assigneeId;
    const priority = task.risk === "write" ? "P1" : "P2";
    const taskColor = task.status === "failed" ? "#ff6b70"
      : task.status === "completed" ? "#69d99f"
        : task.status === "awaiting_approval" ? "#f1bd67" : (assignee?.color || "#65bdf0");
    const row = element("article", "task-mini");
    row.style.setProperty("--task-color", taskColor);
    row.appendChild(element("div", "task-priority", priority));
    const content = element("div", "task-content");
    content.append(
      element("strong", "", task.title),
      element("p", "", `${taskStatusLabel[task.status] || task.status} · 담당: ${assigneeName} · ${project?.name || "general"} · ${formatTime(task.updated_at)}`),
    );
    const badges = element("div", "task-badges");
    badges.append(
      element("span", "", `#${task.id.slice(0, 6)}`),
      element("span", task.status === "awaiting_approval" ? "approval-needed" : "", taskPhaseByStatus[task.status] || "TASK"),
    );
    row.append(content, badges);
    ui.taskMiniList.appendChild(row);
  });
}

function renderAgentLoad() {
  ui.agentLoadList.replaceChildren();
  const todayEvents = office.events.filter((event) => isToday(event.created_at));
  const loads = office.agents.map((agent) => ({
    agent,
    events: todayEvents.filter((event) => event.agent_id === agent.id).length,
  })).sort((a, b) => b.events - a.events).slice(0, 5);
  const max = Math.max(1, ...loads.map((item) => item.events));
  loads.forEach(({ agent, events }) => {
    const row = element("div", "agent-load-row");
    row.style.setProperty("--agent-color", agent.color);
    row.style.setProperty("--load", `${Math.max(4, Math.round((events / max) * 100))}%`);
    const track = element("div", "agent-load-track");
    track.appendChild(element("i", ""));
    row.append(element("b", "", agent.name), track, element("span", "", `${events}회`), element("time", "", "오늘"));
    ui.agentLoadList.appendChild(row);
  });
}

function renderApprovals() {
  const count = office.approvals.length;
  ui.approvalBadge.textContent = String(count);
  ui.approvalBadge.classList.toggle("hidden", count === 0);
  ui.approvalList.replaceChildren();
  if (!count) {
    ui.approvalList.appendChild(element("div", "mini-empty", "승인을 기다리는 업무가 없습니다."));
    return;
  }
  office.approvals.forEach((approval) => {
    const task = office.tasks.find((item) => item.id === approval.task_id);
    const row = element("article", "approval-row");
    row.append(element("strong", "", task?.title || approval.task_id.slice(0, 8)), element("div", "task-meta", `승인 ID · ${approval.id}`));
    const actions = element("div", "approval-actions");
    const approve = element("button", "approve", "실행 승인");
    const reject = element("button", "reject", "거절");
    approve.addEventListener("click", () => decideApproval(approval.id, "approved"));
    reject.addEventListener("click", () => decideApproval(approval.id, "rejected"));
    actions.append(approve, reject); row.appendChild(actions); ui.approvalList.appendChild(row);
  });
}

function renderEvents() {
  ui.eventFeed.replaceChildren();
  office.events.slice(-120).reverse().forEach((event) => {
    const agent = office.agents.find((item) => item.id === event.agent_id);
    const card = element("article", "event");
    card.style.setProperty("--event-color", agent?.color || "#64748b");
    const head = element("div", "event-head");
    head.append(element("span", "event-agent", agent?.name || localComponentLabels[event.agent_id] || event.agent_id), element("time", "event-time", formatTime(event.created_at)));
    card.append(head, element("p", "event-message", event.message));
    ui.eventFeed.appendChild(card);
  });
}

function render() {
  renderTop(); renderAgents(); renderMessageComposer(); renderProjects(); renderModelSettings(); renderTasks(); renderAgentLoad(); renderApprovals(); renderEvents();
}

function openDrawer(name) {
  if (!name || name === "none") { closeDrawer(); return; }
  office.drawer = name;
  const [kicker, titleValue] = drawerMeta[name];
  ui.drawerKicker.textContent = kicker; ui.drawerTitle.textContent = titleValue;
  document.querySelectorAll(".drawer-page").forEach((page) => page.classList.add("hidden"));
  document.getElementById(`drawer-${name}`).classList.remove("hidden");
  ui.drawer.classList.remove("hidden");
  document.querySelectorAll(".rail-button").forEach((button) => button.classList.toggle("active", button.dataset.drawer === name));
}

function closeDrawer() {
  office.drawer = null; ui.drawer.classList.add("hidden");
  document.querySelectorAll(".rail-button").forEach((button) => button.classList.toggle("active", button.dataset.drawer === "none"));
}

function toast(message) {
  ui.toast.textContent = message; ui.toast.classList.remove("hidden");
  window.clearTimeout(toast.timer); toast.timer = window.setTimeout(() => ui.toast.classList.add("hidden"), 3400);
}

async function api(path, options = {}) {
  const response = await fetch(path, { headers: { "Content-Type": "application/json" }, ...options });
  if (!response.ok) {
    const body = await response.json().catch(() => ({}));
    throw new Error(body.detail || `HTTP ${response.status}`);
  }
  return response.json();
}

async function refresh() {
  try {
    const data = await api("/api/office");
    office.name = data.office; office.providerMode = data.provider_mode; office.modelExecution = data.model_execution;
    office.runtime = data.runtime || office.runtime;
    office.agents = data.agents; office.states = new Map(data.agent_states.map((state) => [state.agent_id, state]));
    office.projects = data.projects; office.tasks = data.tasks; office.events = data.events; office.approvals = data.approvals;
    office.usage = data.usage || office.usage;
    office.models = data.models || office.models;
    if (!office.selectedAgentId && office.agents.length) office.selectedAgentId = office.agents[0].id;
    ui.online.textContent = "● ONLINE"; ui.online.className = "connection-chip online";
    render();
  } catch (error) {
    ui.online.textContent = "● OFFLINE"; ui.online.className = "connection-chip";
  }
}

function connectSocket() {
  const protocol = location.protocol === "https:" ? "wss" : "ws";
  const socket = new WebSocket(`${protocol}://${location.host}/ws/events`);
  socket.addEventListener("message", (message) => {
    const event = JSON.parse(message.data);
    office.events.push(event); applyEvent(event, true); render();
    window.setTimeout(refresh, 450);
  });
  socket.addEventListener("close", () => window.setTimeout(connectSocket, 2500));
}

async function decideApproval(id, decision) {
  try {
    await api(`/api/approvals/${id}`, { method: "POST", body: JSON.stringify({ decision, resolved_by: "dashboard" }) });
    toast(decision === "approved" ? "실행을 승인했습니다." : "업무를 안전하게 멈췄습니다.");
    await refresh();
  } catch (error) { toast(error.message); }
}

document.querySelectorAll("[data-drawer]").forEach((button) => button.addEventListener("click", () => openDrawer(button.dataset.drawer)));
document.querySelectorAll("[data-close-drawer]").forEach((button) => button.addEventListener("click", closeDrawer));
document.addEventListener("keydown", (event) => { if (event.key === "Escape") closeDrawer(); });

ui.taskForm.addEventListener("submit", async (event) => {
  event.preventDefault(); ui.taskMessage.textContent = "비서실장에게 전달하는 중…"; ui.taskMessage.className = "form-message";
  try {
    const projectId = ui.taskProject.value || null;
    await api("/api/tasks", { method: "POST", body: JSON.stringify({
      project_id: projectId, title: document.getElementById("task-title").value,
      request: document.getElementById("task-request").value, risk: projectId ? "write" : "read",
    }) });
    ui.taskForm.reset(); ui.taskMessage.textContent = "업무를 접수했습니다. 사무실을 확인해보세요.";
    toast("비서실장이 새 업무를 접수했습니다."); closeDrawer(); await refresh();
  } catch (error) { ui.taskMessage.textContent = error.message; ui.taskMessage.className = "form-message error"; }
});

ui.projectForm.addEventListener("submit", async (event) => {
  event.preventDefault(); ui.projectMessage.textContent = "저장소를 확인하는 중…"; ui.projectMessage.className = "form-message";
  try {
    await api("/api/projects", { method: "POST", body: JSON.stringify({ name: document.getElementById("project-name").value || null, path: document.getElementById("project-path").value }) });
    ui.projectForm.reset(); ui.projectMessage.textContent = "프로젝트를 등록했습니다."; toast("새 프로젝트가 사무실에 들어왔습니다."); await refresh();
  } catch (error) { ui.projectMessage.textContent = error.message; ui.projectMessage.className = "form-message error"; }
});

ui.agentMessageForm.addEventListener("submit", async (event) => {
  event.preventDefault();
  const message = ui.agentMessage.value.trim();
  const targetId = office.messageTargetId || "system";
  if (!message || !targetId) return;
  try {
    showBubble(targetId, message, 5);
    await api(`/api/agents/${targetId}/messages`, { method: "POST", body: JSON.stringify({ message }) });
    ui.agentMessage.value = ""; toast("에이전트에게 메시지를 전달했습니다.");
  } catch (error) { toast(error.message); }
});

ui.agentMessageOpen.addEventListener("click", () => {
  if (!office.selectedAgentId) return;
  office.messageTargetId = office.selectedAgentId;
  renderMessageComposer();
  ui.agentMessage.focus();
});

ui.demoButton.addEventListener("click", async () => {
  try {
    await api("/api/tasks", { method: "POST", body: JSON.stringify({ title: "사무실 시운전", request: "각 담당자가 운영 상태를 확인하고 오늘 할 일을 한 줄씩 이야기해줘.", project_id: null, risk: "read" }) });
    toast("시운전 업무를 시작했습니다."); await refresh();
  } catch (error) { toast(error.message); }
});

canvas.addEventListener("click", (event) => {
  const bounds = canvas.getBoundingClientRect();
  const transform = office.canvasTransform;
  const deviceX = (event.clientX - bounds.left) * transform.dpr;
  const deviceY = (event.clientY - bounds.top) * transform.dpr;
  const x = (deviceX - transform.offsetX) / transform.scale;
  const y = (deviceY - transform.offsetY) / transform.scale;
  let nearest = null; let distance = 45;
  const visibleIds = new Set(visibleAgents().map((agent) => agent.id));
  office.actors.forEach((actor, id) => {
    if (!visibleIds.has(id)) return;
    const d = Math.hypot(actor.x - x, actor.y - y);
    if (d < distance) { nearest = id; distance = d; }
  });
  if (nearest) selectAgent(nearest);
});

function updateClock() {
  const now = new Date();
  ui.clock.textContent = `${String(now.getHours()).padStart(2, "0")}시 ${String(now.getMinutes()).padStart(2, "0")}분 ${String(now.getSeconds()).padStart(2, "0")}초`;
  renderTop();
}

resizeCanvas();
new ResizeObserver(resizeCanvas).observe(document.querySelector(".visual-zone"));
window.addEventListener("resize", resizeCanvas);
refresh(); connectSocket(); drawOffice(); updateClock();
window.setInterval(refresh, 5000);
window.setInterval(updateClock, 1000);
window.setInterval(cycleIdleLife, 17000);
