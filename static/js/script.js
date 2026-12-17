// ---- Mobile sidebar ----
const sidebar = document.getElementById("sidebar");
const overlay = document.getElementById("overlay");
const menuBtn = document.getElementById("menuBtn");

if (menuBtn) {
  const toggle = () => {
    sidebar.classList.toggle("open");
    overlay.classList.toggle("open");
  };
  menuBtn.addEventListener("click", toggle);
  overlay.addEventListener("click", toggle);
}

// ---- Ask before deleting ----
document.querySelectorAll("form[data-confirm]").forEach((form) => {
  form.addEventListener("submit", (event) => {
    if (!confirm(form.dataset.confirm)) event.preventDefault();
  });
});

// ---- Check that passwords match on the register page ----
const password = document.getElementById("password");
const confirmPassword = document.getElementById("confirmPassword");

if (password && confirmPassword) {
  const check = () => {
    confirmPassword.setCustomValidity(
      password.value === confirmPassword.value ? "" : "Passwords do not match");
  };
  password.addEventListener("input", check);
  confirmPassword.addEventListener("input", check);
}

// ---- Charts (Chart.js) ----
const COLORS = {
  Food: "#e8710a", Transportation: "#2563eb", Shopping: "#db2777", Education: "#7c3aed",
  Entertainment: "#0d9488", Healthcare: "#dc2626", Bills: "#a16207", Other: "#64748b",
};

document.querySelectorAll("canvas[data-chart]").forEach((canvas) => {
  if (typeof Chart === "undefined") {
    canvas.parentElement.textContent = "Charts need an internet connection to load Chart.js.";
    return;
  }

  const type = canvas.dataset.chart;
  const labels = JSON.parse(canvas.dataset.labels);
  const values = JSON.parse(canvas.dataset.values);
  const money = (n) => canvas.dataset.currency +
    Number(n).toLocaleString("en-US", { maximumFractionDigits: 2 });
  const isDoughnut = type === "doughnut";

  Chart.defaults.font.family = '"Plus Jakarta Sans", system-ui, sans-serif';
  Chart.defaults.color = "#66708a";

  new Chart(canvas, {
    type,
    data: {
      labels,
      datasets: [{
        label: "Spent",
        data: values,
        backgroundColor: isDoughnut ? labels.map((l) => COLORS[l])
          : type === "line" ? "rgba(79,70,229,.12)" : "#4f46e5",
        borderColor: isDoughnut ? "#fff" : "#4f46e5",
        borderWidth: isDoughnut ? 2 : type === "line" ? 3 : 0,
        borderRadius: type === "bar" ? 8 : 0,
        maxBarThickness: 44,
        fill: type === "line",
        tension: 0.3,
        cubicInterpolationMode: "monotone",
      }],
    },
    options: {
      maintainAspectRatio: false,
      plugins: {
        legend: { display: isDoughnut, position: "bottom" },
        tooltip: { callbacks: { label: (item) => " " + money(item.raw) } },
      },
      scales: isDoughnut ? {} : {
        x: { grid: { display: false } },
        y: { beginAtZero: true, ticks: { callback: money }, border: { display: false } },
      },
    },
  });
});
