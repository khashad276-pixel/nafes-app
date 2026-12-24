(function () {
  const gate = document.getElementById("pinGate");
  const content = document.getElementById("examContent");
  const input = document.getElementById("pinInput");
  const btn = document.getElementById("verifyPinBtn");
  const err = document.getElementById("pinError");
  const banner = document.getElementById("studentBanner");

  if (!gate || !input || !btn) return;

  const examId = gate.getAttribute("data-exam-id") || "test1";

  async function verifyPin() {
    const pin = (input.value || "").replace(/\D/g, "");
    err.textContent = "";
    if (pin.length !== 4) {
      err.textContent = "يرجى إدخال 4 أرقام.";
      return;
    }

    btn.disabled = true;
    btn.textContent = "جاري التحقق...";
    try {
      const res = await fetch("/api/omr/verify-pin", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ pin, exam_id: examId }),
      });
      const data = await res.json();
      if (!res.ok || !data.ok) {
        err.textContent = data.error || "الرمز السري غير صحيح.";
        btn.disabled = false;
        btn.textContent = "دخول الاختبار";
        return;
      }

      window.NAFES_STUDENT = {
        student_id: data.student_id,
        student_name: data.student_name,
        grade_name: data.grade_name,
        class_name: data.class_name,
      };
      banner.textContent = `الطالب: ${data.student_name} | الصف: ${data.grade_name || "-"} | الفصل: ${data.class_name || "-"}`;
      gate.classList.add("hidden");
      content.classList.remove("hidden");
    } catch {
      err.textContent = "تعذر الاتصال بالخادم، حاول مرة أخرى.";
      btn.disabled = false;
      btn.textContent = "دخول الاختبار";
    }
  }

  btn.addEventListener("click", verifyPin);
  input.addEventListener("keydown", (e) => {
    if (e.key === "Enter") verifyPin();
  });
})();

