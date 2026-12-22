const rawText = document.getElementById("rawText");
const parseBtn = document.getElementById("parseBtn");
const clearBtn = document.getElementById("clearBtn");
const stats = document.getElementById("stats");
const errorBox = document.getElementById("errorBox");
const resultBox = document.getElementById("resultBox");

function updateStats() {
  const text = rawText.value.trim();
  const lines = text ? text.split(/\r?\n/).filter((l) => l.trim()).length : 0;
  const words = text ? text.split(/\s+/).length : 0;
  stats.textContent = "الأسطر: " + lines + " | الكلمات: " + words;
}

rawText.addEventListener("input", updateStats);

clearBtn.addEventListener("click", () => {
  rawText.value = "";
  errorBox.textContent = "";
  resultBox.innerHTML = "";
  updateStats();
});

parseBtn.addEventListener("click", async () => {
  errorBox.textContent = "";
  resultBox.innerHTML = "";
  const text = rawText.value.trim();
  if (!text) {
    errorBox.textContent = "الرجاء لصق النص أولاً.";
    return;
  }

  try {
    const res = await fetch("/api/paste-import/parse", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ text })
    });
    const data = await res.json();
    if (!res.ok || !data.ok) {
      errorBox.textContent = data.error || "حدث خطأ أثناء التحليل.";
      return;
    }

    data.lines.forEach((line, idx) => {
      const card = document.createElement("div");
      card.className = "line-card";
      const input = document.createElement("input");
      input.type = "text";
      input.value = line;
      const label = document.createElement("span");
      label.textContent = (idx + 1) + ".";
      card.appendChild(label);
      card.appendChild(input);
      resultBox.appendChild(card);
    });
  } catch (e) {
    errorBox.textContent = "تعذر الاتصال بالخادم.";
  }
});
