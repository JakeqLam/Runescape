(() => {
  const body = document.body;
  const toast = document.querySelector(".toast");
  let toastTimer;
  const parseTime = (label) => {
    const parts = label.trim().split(":").map(Number);
    if (parts.length !== 3 || parts.some(Number.isNaN)) return 0;
    return parts[0] * 3600 + parts[1] * 60 + parts[2];
  };
  let elapsedSeconds = parseTime(document.querySelector("[data-timer]")?.textContent || "00:00:00");
  let activeSeconds = parseTime(document.querySelector("[data-active]")?.textContent || "00:00:00");
  let timerHandle = null;
  const reducedMotion = window.matchMedia("(prefers-reduced-motion: reduce)").matches;
  const scrollTo = (selector) => document.querySelector(selector)?.scrollIntoView({
    behavior: reducedMotion ? "auto" : "smooth",
    block: "nearest",
  });

  const announce = (message) => {
    if (!toast || !message) return;
    toast.textContent = message;
    toast.classList.add("visible");
    window.clearTimeout(toastTimer);
    toastTimer = window.setTimeout(() => toast.classList.remove("visible"), 2600);
  };

  document.querySelectorAll("[data-toast]").forEach((button) => {
    button.addEventListener("click", () => announce(button.dataset.toast));
  });

  document.querySelectorAll("[data-phase]").forEach((button) => {
    button.addEventListener("click", () => {
      document.querySelectorAll("[data-phase]").forEach((item) => {
        item.setAttribute("aria-pressed", String(item === button));
      });
      body.dataset.phase = button.dataset.phase;
      const disclosures = [
        ...document.querySelectorAll(".config-group, .inspector-config, .slate-config"),
      ];
      const primaryDisclosure = document.querySelector(
        ".config-group, .inspector-config, .slate-config",
      );
      if (button.dataset.phase === "configure") {
        if (primaryDisclosure) primaryDisclosure.open = true;
        scrollTo(".config-group, .inspector-config, .slate-config");
      } else if (button.dataset.phase === "monitor") {
        disclosures.forEach((item) => { item.open = false; });
        scrollTo(".time-band, .ledger-time, .slate-metrics");
      } else {
        disclosures.forEach((item) => { item.open = false; });
        scrollTo(".event-focus, .timeline-panel, .slate-evidence");
      }
      announce(`${button.textContent} view selected. Local prototype only.`);
    });
  });

  document.querySelectorAll("[data-tab]").forEach((button) => {
    button.addEventListener("click", () => {
      document.querySelectorAll("[data-tab]").forEach((item) => {
        item.setAttribute("aria-pressed", String(item === button));
      });
      announce(`${button.textContent.trim()} selected. No persisted log data is changed.`);
    });
  });

  document.querySelectorAll(".rail-activity").forEach((button) => {
    button.addEventListener("click", () => {
      if (button.dataset.toast) {
        announce(button.dataset.toast);
        return;
      }
      document.querySelectorAll(".rail-activity").forEach((item) => {
        const selected = item === button;
        item.classList.toggle("selected", selected);
        item.setAttribute("aria-pressed", String(selected));
      });
      announce(`${button.getAttribute("aria-label")} selected in the concept preview.`);
    });
  });

  const timeLabels = document.querySelectorAll("[data-timer]");
  const formatTime = (seconds) => {
    const hours = String(Math.floor(seconds / 3600)).padStart(2, "0");
    const minutes = String(Math.floor((seconds % 3600) / 60)).padStart(2, "0");
    const remainder = String(seconds % 60).padStart(2, "0");
    return `${hours}:${minutes}:${remainder}`;
  };
  const setRunning = (running, announceChange = true) => {
    body.dataset.demo = running ? "running" : "stopped";
    document.querySelectorAll("[data-life]").forEach((item) => {
      item.textContent = running ? "Running · demo" : "Stopped · demo";
    });
    document.querySelectorAll("[data-operation]").forEach((item) => {
      item.textContent = running ? "Waiting for a fresh observation" : "Demo ended";
    });
    document.querySelectorAll("[data-footer-state]").forEach((item) => {
      item.textContent = running ? "Running · local demo only" : "Stopped · review prototype";
    });
    document.querySelectorAll("[data-demo-start]").forEach((item) => {
      item.disabled = running;
    });
    document.querySelectorAll("[data-demo-stop]").forEach((item) => {
      item.disabled = !running;
    });
    if (running) {
      if (timerHandle) window.clearInterval(timerHandle);
      timerHandle = window.setInterval(() => {
        elapsedSeconds += 1;
        activeSeconds += 1;
        timeLabels.forEach((item) => { item.textContent = formatTime(elapsedSeconds); });
        document.querySelectorAll("[data-active]").forEach((item) => { item.textContent = formatTime(activeSeconds); });
      }, 1000);
      if (announceChange) announce("Demo started. No game client or bot was started.");
    } else {
      if (timerHandle) window.clearInterval(timerHandle);
      timerHandle = null;
      if (announceChange) announce("Demo stopped. This page did not send any game input.");
    }
  };

  document.querySelectorAll("[data-demo-start]").forEach((button) => {
    button.addEventListener("click", () => setRunning(true));
  });
  document.querySelectorAll("[data-demo-stop]").forEach((button) => {
    button.addEventListener("click", () => setRunning(false));
  });

  if (body.classList.contains("ledger")) setRunning(true, false);
})();
