(() => {
  const renderCharts = () => {
    document.querySelectorAll("[data-chart]").forEach((element) => {
      if (!window.Plotly) {
        const fallback = element.parentElement?.querySelector(".chart-data");
        if (fallback) fallback.open = true;
        return;
      }
      try {
        const chart = JSON.parse(element.dataset.chart);
        window.Plotly.newPlot(
          element,
          chart.data,
          {
            ...chart.layout,
            autosize: true,
            height: 320,
          },
          {
            responsive: true,
            displaylogo: false,
            displayModeBar: false,
          },
        );
      } catch (error) {
        const fallback = element.parentElement?.querySelector(".chart-data");
        if (fallback) fallback.open = true;
        console.error("Chart rendering failed", error);
      }
    });
  };

  if (document.readyState === "loading") {
    document.addEventListener("DOMContentLoaded", renderCharts);
  } else {
    renderCharts();
  }

  document.body.addEventListener("htmx:responseError", () => {
    const error = document.getElementById("htmx-error");
    if (error) error.hidden = false;
  });

  document.body.addEventListener("htmx:beforeRequest", () => {
    const error = document.getElementById("htmx-error");
    if (error) error.hidden = true;
  });
})();
