if (window.Chart) {
  document.querySelectorAll("[data-chart]").forEach(canvas => {
    const values = Object.entries(JSON.parse(canvas.dataset.values));
    if (!values.some(([, value]) => value !== null && (canvas.dataset.chart !== "doughnut" || value !== 0))) return;
    const type = canvas.dataset.chart;
    const color = type === "doughnut" ? ["#075985", "#168fc0", "#91d7f8"] : "#0875a8";
    canvas.hidden = false;
    new Chart(canvas, {
      type,
      data: {
        labels: values.map(([label]) => label),
        datasets: [{ label: canvas.dataset.title, data: values.map(([, value]) => value),
          borderColor: color, backgroundColor: color }]
      },
      options: { responsive: true, plugins: { legend: { display: type === "doughnut" } } }
    });
    canvas.parentElement.querySelector("details").open = false;
  });
}
