// FraudLens login — GSAP timeline + text scramble + mouse parallax

const $ = (s) => document.querySelector(s);
const $$ = (s) => document.querySelectorAll(s);

const form = $("#loginForm");
const btn = $("#loginBtn");
const err = $("#loginError");
const spinner = btn.querySelector(".spinner");
const label = btn.querySelector(".btn-label");

// If already logged in, jump straight to dashboard.
(async () => {
  try {
    const r = await fetch("/api/auth/me");
    if (r.ok) window.location.replace("/");
  } catch {}
})();


// ---------- Text scramble effect (cybersecurity classic) ----------
class TextScramble {
  constructor(el) {
    this.el = el;
    this.chars = "!<>-_\\/[]{}—=+*^?#$%&@01010xDEADBEEFRISK";
    this.update = this.update.bind(this);
  }
  setText(newText) {
    const oldText = this.el.innerText;
    const length = Math.max(oldText.length, newText.length);
    const promise = new Promise((resolve) => (this.resolve = resolve));
    this.queue = [];
    for (let i = 0; i < length; i++) {
      const from = oldText[i] || "";
      const to = newText[i] || "";
      const start = Math.floor(Math.random() * 30);
      const end = start + Math.floor(Math.random() * 30) + 12;
      this.queue.push({ from, to, start, end });
    }
    cancelAnimationFrame(this.frameRequest);
    this.frame = 0;
    this.update();
    return promise;
  }
  update() {
    let output = "";
    let complete = 0;
    for (let i = 0; i < this.queue.length; i++) {
      let { from, to, start, end, char } = this.queue[i];
      if (this.frame >= end) {
        complete++;
        output += to;
      } else if (this.frame >= start) {
        if (!char || Math.random() < 0.28) {
          char = this.chars[Math.floor(Math.random() * this.chars.length)];
          this.queue[i].char = char;
        }
        output += `<span class="scramble-char">${char}</span>`;
      } else {
        output += from;
      }
    }
    this.el.innerHTML = output;
    if (complete === this.queue.length) {
      if (this.resolve) this.resolve();
    } else {
      this.frameRequest = requestAnimationFrame(this.update);
      this.frame++;
    }
  }
}


// ---------- GSAP entry timeline ----------
function runEntryAnimation() {
  if (typeof gsap === "undefined") {
    document.documentElement.classList.add("no-gsap");
    // Make sure everything is visible if GSAP failed to load
    return;
  }

  // Pre-set all elements to known state — failsafe against any inline-style residue
  const all = ".login-card, .login-brand, .login-title, .login-sub, .field, .login-submit, .login-hint, .login-footer, .float-ic";
  gsap.set(all, { clearProps: "all" });

  const tl = gsap.timeline({
    defaults: { ease: "power3.out" },
    onComplete: () => {
      // Lock final state — remove any inline styles GSAP added
      gsap.set(".login-submit", { clearProps: "all" });
      gsap.set(".login-hint, .login-footer", { clearProps: "transform,opacity" });
    },
  });

  // Background icons pop in (springy)
  tl.from(".float-ic", {
    scale: 0,
    opacity: 0,
    rotation: -45,
    duration: 0.9,
    stagger: { each: 0.08, from: "random" },
    ease: "back.out(1.6)",
  }, 0);

  // Card slides up + unblurs
  tl.from(".login-card", {
    y: 60,
    opacity: 0,
    scale: 0.92,
    filter: "blur(14px)",
    duration: 0.9,
  }, 0.1);

  // Brand block
  tl.from(".login-brand", { x: -30, opacity: 0, duration: 0.55 }, 0.5);

  // Title (will scramble in)
  tl.from(".login-title", { y: 18, opacity: 0, duration: 0.45 }, 0.55);
  tl.from(".login-sub",   { y: 14, opacity: 0, duration: 0.4  }, 0.7);

  // Form fields
  tl.from(".field", { y: 16, opacity: 0, duration: 0.45, stagger: 0.1 }, 0.8);

  // Submit button — explicit settle to opacity:1 to be safe
  tl.from(".login-submit", { y: 16, opacity: 0, scale: 0.95, duration: 0.5, ease: "back.out(1.4)" }, 1.05);

  // Hint + footer
  tl.from(".login-hint",   { y: 12, opacity: 0, duration: 0.5 }, 1.2);
  tl.from(".login-footer", { y: 8,  opacity: 0, duration: 0.4 }, 1.35);

  // ---- Continuous floating icons ----
  gsap.utils.toArray(".float-ic").forEach((el, i) => {
    gsap.to(el, {
      y:        gsap.utils.random(-40, -15),
      x:        gsap.utils.random(-20, 25),
      rotation: gsap.utils.random(-12, 12),
      duration: gsap.utils.random(7, 12),
      repeat:   -1,
      yoyo:     true,
      ease:     "sine.inOut",
      delay:    1.5 + i * 0.2,
    });
  });

  // ---- Text scramble on the title (signature effect) ----
  const titleEl = $(".login-title");
  if (titleEl) {
    const finalTitle = titleEl.innerText;
    setTimeout(() => {
      const fx = new TextScramble(titleEl);
      fx.setText(finalTitle);
    }, 900);
  }

  // ---- Mouse parallax on background icons ----
  const bgIcons = $$(".float-ic");
  document.addEventListener("mousemove", (e) => {
    const cx = window.innerWidth / 2;
    const cy = window.innerHeight / 2;
    const dx = (e.clientX - cx) / cx;  // -1 .. 1
    const dy = (e.clientY - cy) / cy;
    bgIcons.forEach((el, i) => {
      const depth = 12 + (i % 3) * 8;
      gsap.to(el, {
        x: `+=${dx * depth * 0.15}`,
        y: `+=${dy * depth * 0.15}`,
        duration: 0.6,
        ease: "power2.out",
        overwrite: "auto",
      });
    });
  });

  // ---- Card subtle tilt on hover ----
  const card = $(".login-card");
  if (card) {
    card.addEventListener("mousemove", (e) => {
      const rect = card.getBoundingClientRect();
      const cx = rect.left + rect.width / 2;
      const cy = rect.top + rect.height / 2;
      const rx = ((e.clientY - cy) / rect.height) * -4;
      const ry = ((e.clientX - cx) / rect.width)  *  4;
      gsap.to(card, { rotateX: rx, rotateY: ry, transformPerspective: 900, duration: 0.4 });
    });
    card.addEventListener("mouseleave", () => {
      gsap.to(card, { rotateX: 0, rotateY: 0, duration: 0.6, ease: "power3.out" });
    });
  }
}

// GSAP loads synchronously now, so run immediately
runEntryAnimation();


// ---------- Submit ----------
function setLoading(on) {
  btn.disabled = on;
  spinner.classList.toggle("hidden", !on);
  label.style.opacity = on ? "0.7" : "1";
}

function showError(msg) {
  err.textContent = msg;
  err.classList.remove("hidden");
  if (typeof gsap !== "undefined") {
    gsap.fromTo(err, { x: 0 }, {
      x: 0, duration: 0.5, ease: "power2.out",
      keyframes: { x: [0, -8, 8, -5, 5, -2, 2, 0] },
    });
  }
}

form.addEventListener("submit", async (e) => {
  e.preventDefault();
  err.classList.add("hidden");

  const username = $("#loginUsername").value.trim();
  const password = $("#loginPassword").value;
  if (!username || !password) {
    showError("Username and password are required.");
    return;
  }

  setLoading(true);
  try {
    const res = await fetch("/api/auth/login", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ username, password }),
    });
    if (!res.ok) {
      const data = await res.json().catch(() => ({}));
      showError(data.detail || `Sign-in failed (${res.status})`);
      setLoading(false);
      return;
    }
    if (typeof gsap !== "undefined") {
      await gsap.to(".login-shell", {
        y: -20, opacity: 0, scale: 0.97, duration: 0.45, ease: "power3.in",
      });
    }
    window.location.replace("/");
  } catch (e) {
    showError("Network error — is the server running?");
    setLoading(false);
  }
});
