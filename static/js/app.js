// Navigation toggle
const navToggle = document.querySelector("[data-nav-toggle]");
const siteNav = document.querySelector("[data-site-nav]");

if (navToggle && siteNav) {
  navToggle.addEventListener("click", () => {
    siteNav.classList.toggle("is-open");
  });
}

// Theme management
const THEME_KEY = "bookly-theme";

function getStoredTheme() {
  return localStorage.getItem(THEME_KEY);
}

function setTheme(theme) {
  document.documentElement.setAttribute("data-theme", theme);
  localStorage.setItem(THEME_KEY, theme);
}

function initTheme() {
  const storedTheme = getStoredTheme();
  if (storedTheme) {
    setTheme(storedTheme);
  } else if (window.matchMedia("(prefers-color-scheme: dark)").matches) {
    setTheme("dark");
  }
}

function toggleTheme() {
  const currentTheme = document.documentElement.getAttribute("data-theme");
  setTheme(currentTheme === "dark" ? "light" : "dark");
}

// Initialize theme on page load
initTheme();

// Add theme toggle button functionality
const themeToggle = document.querySelector("[data-theme-toggle]");
if (themeToggle) {
  themeToggle.addEventListener("click", toggleTheme);
}

// Scroll reveal animations
const revealItems = document.querySelectorAll(".reveal");
if ("IntersectionObserver" in window) {
  const observer = new IntersectionObserver(
    (entries) => {
      entries.forEach((entry) => {
        if (entry.isIntersecting) {
          entry.target.classList.add("is-visible");
          observer.unobserve(entry.target);
        }
      });
    },
    { threshold: 0.12 }
  );
  revealItems.forEach((item) => observer.observe(item));
} else {
  revealItems.forEach((item) => item.classList.add("is-visible"));
}

// Auto-hide messages
const messageStack = document.querySelector("[data-messages]");
if (messageStack) {
  window.setTimeout(() => {
    messageStack.style.opacity = "0";
    messageStack.style.transform = "translateY(-8px)";
    window.setTimeout(() => {
      messageStack.remove();
    }, 300);
  }, 4200);
}

// Genre chart drawing
function drawGenreChart(canvas) {
  const raw = canvas.dataset.genres || "[]";
  let data = [];
  try {
    data = JSON.parse(raw);
  } catch (error) {
    data = [];
  }
  const ctx = canvas.getContext("2d");
  const ratio = window.devicePixelRatio || 1;
  const width = canvas.clientWidth || canvas.parentElement.clientWidth;
  const height = Number(canvas.getAttribute("height")) || 220;
  canvas.width = width * ratio;
  canvas.height = height * ratio;
  ctx.scale(ratio, ratio);
  ctx.clearRect(0, 0, width, height);

  if (!data.length) {
    ctx.fillStyle = "#63706d";
    ctx.font = "14px Inter, sans-serif";
    ctx.fillText("No collection data yet.", 12, 26);
    return;
  }

  const palette = ["#1f6f5b", "#c47a28", "#285f8f", "#b64b57", "#6d6b3f", "#423b77"];
  const max = Math.max(...data.map((item) => item.total), 1);
  const barGap = 12;
  const barWidth = Math.max((width - barGap * (data.length + 1)) / data.length, 20);

  data.forEach((item, index) => {
    const barHeight = Math.max((item.total / max) * (height - 72), 8);
    const x = barGap + index * (barWidth + barGap);
    const y = height - barHeight - 36;
    ctx.fillStyle = palette[index % palette.length];
    ctx.fillRect(x, y, barWidth, barHeight);
    ctx.fillStyle = "#17211f";
    ctx.font = "700 12px Inter, sans-serif";
    ctx.fillText(String(item.total), x, y - 8);
    ctx.save();
    ctx.translate(x + 2, height - 16);
    ctx.rotate(-0.3);
    ctx.fillStyle = "#63706d";
    ctx.font = "12px Inter, sans-serif";
    ctx.fillText(item.genre, 0, 0);
    ctx.restore();
  });
}

const genreChart = document.getElementById("genreChart");
if (genreChart) {
  drawGenreChart(genreChart);
  window.addEventListener("resize", () => drawGenreChart(genreChart));
}

// Modal functionality
function openModal(modalId) {
  const modal = document.getElementById(modalId);
  if (modal) {
    modal.classList.add("is-open");
    document.body.style.overflow = "hidden";
  }
}

function closeModal(modalId) {
  const modal = document.getElementById(modalId);
  if (modal) {
    modal.classList.remove("is-open");
    document.body.style.overflow = "";
  }
}

// Close modal on overlay click
document.querySelectorAll(".modal-overlay").forEach((overlay) => {
  overlay.addEventListener("click", (e) => {
    if (e.target === overlay) {
      overlay.classList.remove("is-open");
      document.body.style.overflow = "";
    }
  });
});

// Close modal on Escape key
document.addEventListener("keydown", (e) => {
  if (e.key === "Escape") {
    document.querySelectorAll(".modal-overlay.is-open").forEach((modal) => {
      modal.classList.remove("is-open");
      document.body.style.overflow = "";
    });
  }
});

// Form validation and loading states
document.querySelectorAll("form[data-ajax]").forEach((form) => {
  form.addEventListener("submit", async (e) => {
    e.preventDefault();
    const submitBtn = form.querySelector('button[type="submit"]');
    const originalText = submitBtn.textContent;

    submitBtn.classList.add("btn-loading");
    submitBtn.disabled = true;

    try {
      const formData = new FormData(form);
      const response = await fetch(form.action, {
        method: form.method,
        body: formData,
        headers: {
          "X-Requested-With": "XMLHttpRequest",
        },
      });

      const data = await response.json();

      if (data.success) {
        showToast(data.message || "Success!", "success");
        if (data.redirect) {
          window.location.href = data.redirect;
        }
      } else {
        showToast(data.error || "An error occurred.", "error");
      }
    } catch (error) {
      showToast("Network error. Please try again.", "error");
    } finally {
      submitBtn.classList.remove("btn-loading");
      submitBtn.textContent = originalText;
      submitBtn.disabled = false;
    }
  });
});

// Toast notifications
function showToast(message, type = "info") {
  const container = document.querySelector(".toast-container") || createToastContainer();
  const toast = document.createElement("div");
  toast.className = `toast toast-${type}`;
  toast.textContent = message;
  container.appendChild(toast);

  setTimeout(() => {
    toast.style.opacity = "0";
    toast.style.transform = "translateX(100%)";
    setTimeout(() => toast.remove(), 300);
  }, 4000);
}

function createToastContainer() {
  const container = document.createElement("div");
  container.className = "toast-container";
  document.body.appendChild(container);
  return container;
}

// Search autocomplete
const searchInputs = document.querySelectorAll("[data-autocomplete]");
searchInputs.forEach((input) => {
  const endpoint = input.dataset.autocomplete;
  let debounceTimer;

  input.addEventListener("input", (e) => {
    clearTimeout(debounceTimer);
    const query = e.target.value;

    if (query.length < 2) {
      hideAutocomplete(input);
      return;
    }

    debounceTimer = setTimeout(async () => {
      try {
        const response = await fetch(`${endpoint}?q=${encodeURIComponent(query)}`);
        const data = await response.json();
        showAutocomplete(input, data.results);
      } catch (error) {
        console.error("Autocomplete error:", error);
      }
    }, 300);
  });

  input.addEventListener("blur", () => {
    setTimeout(() => hideAutocomplete(input), 200);
  });
});

function showAutocomplete(input, results) {
  let dropdown = input.parentElement.querySelector(".autocomplete-dropdown");

  if (!dropdown) {
    dropdown = document.createElement("div");
    dropdown.className = "autocomplete-dropdown";
    dropdown.style.cssText = `
      position: absolute;
      top: 100%;
      left: 0;
      right: 0;
      background: var(--surface);
      border: 1px solid var(--line);
      border-radius: var(--radius);
      box-shadow: var(--shadow);
      max-height: 300px;
      overflow-y: auto;
      z-index: 10;
    `;
    input.parentElement.style.position = "relative";
    input.parentElement.appendChild(dropdown);
  }

  dropdown.innerHTML = results
    .map(
      (item) => `
      <a href="/books/${item.id}/" class="autocomplete-item" style="
        display: block;
        padding: 10px 12px;
        border-bottom: 1px solid var(--line);
        color: var(--ink);
        text-decoration: none;
      ">
        <strong>${escapeHtml(item.title)}</strong>
        <br><small style="color: var(--muted);">${escapeHtml(item.author)}</small>
      </a>
    `
    )
    .join("");

  if (results.length === 0) {
    dropdown.innerHTML = '<div style="padding: 10px 12px; color: var(--muted);">No results found</div>';
  }
}

function hideAutocomplete(input) {
  const dropdown = input.parentElement.querySelector(".autocomplete-dropdown");
  if (dropdown) {
    dropdown.remove();
  }
}

function escapeHtml(text) {
  const div = document.createElement("div");
  div.textContent = text;
  return div.innerHTML;
}

// Copy to clipboard
document.querySelectorAll("[data-copy]").forEach((el) => {
  el.addEventListener("click", async () => {
    const text = el.dataset.copy;
    try {
      await navigator.clipboard.writeText(text);
      showToast("Copied to clipboard!", "success");
    } catch (error) {
      showToast("Failed to copy", "error");
    }
  });
});

// Confirm delete
document.querySelectorAll("[data-confirm]").forEach((el) => {
  el.addEventListener("click", (e) => {
    const message = el.dataset.confirm || "Are you sure?";
    if (!window.confirm(message)) {
      e.preventDefault();
    }
  });
});

// Export this module's functions for use in templates
window.Bookly = {
  openModal,
  closeModal,
  showToast,
  toggleTheme,
};
