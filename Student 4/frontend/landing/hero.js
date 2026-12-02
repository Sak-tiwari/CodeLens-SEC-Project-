/* CodeLens landing page: scroll-driven hero, login hand-off, contact form, legal dialogs.
   Plain JavaScript, no dependencies. */
"use strict";

/* ================================================================== integration hooks
   LOGIN_URL: where "Try Codelens" goes. The sign-in page is index.html (the root "/" opens this landing page),
   which shows the sign-in form and then routes teachers and students to their dashboards.
   Change it here if your login lives somewhere else, e.g. "/login" or "../index.html".     */
const LOGIN_URL = "/index.html";

/* Called by every "Try Codelens" / data-login element. Replace the body if your app routes
   differently (for example a single-page router call instead of a full page load).        */
function onNavigateToLogin(event) {
  if (event && (event.metaKey || event.ctrlKey || event.shiftKey || event.button === 1)) return; // let "open in new tab" work
  if (event) event.preventDefault();
  if (reduceMotion()) { window.location.assign(LOGIN_URL); return; }
  document.body.classList.add("leaving");
  setTimeout(() => window.location.assign(LOGIN_URL), 220);
}

/* Contact form: POSTs {name, email, topic, message} as JSON. The CodeLens server saves each one
   as a row in the CLIENT_INFO table (backend/app.py, /api/contact). Set to null for a
   client-side-only demo that stores nothing.                                              */
const CONTACT_ENDPOINT = "/api/contact";

/* ================================================================== helpers */
const $ = (s, el = document) => el.querySelector(s);
const $$ = (s, el = document) => Array.from(el.querySelectorAll(s));
const clamp = (v, a = 0, b = 1) => Math.min(b, Math.max(a, v));
const lerp = (a, b, t) => a + (b - a) * t;
const easeInOut = (t) => (t < 0.5 ? 4 * t * t * t : 1 - Math.pow(-2 * t + 2, 3) / 2);
const smoothstep = (a, b, t) => { const x = clamp((t - a) / (b - a)); return x * x * (3 - 2 * x); };
const motionQuery = window.matchMedia("(prefers-reduced-motion: reduce)");
const reduceMotion = () => motionQuery.matches;

/* ================================================================== hero choreography
   Progress p runs 0 -> 1 while the pinned hero is scrolled through. The page scrolls
   normally the whole time (the hero is just a tall section with a sticky inner frame),
   so nothing is trapped: when p reaches 1 the sticky frame releases and the rest of the
   page scrolls on.                                                                      */
const hero = $("#hero"), stage = $("#stage"), clip = $("#glassClip");
const outs = $$(".out", stage);
const heroCta = $("#heroCta"), caret = $("#caret");
let target = 0, current = 0, raf = 0, size = { w: 600, h: 420 };

function measure() { size = { w: stage.offsetWidth, h: stage.offsetHeight }; }

function scrollProgress() {
  const total = hero.offsetHeight - window.innerHeight;
  if (total <= 0) return 1;
  return clamp(-hero.getBoundingClientRect().top / total);
}

function paint(p) {
  const e = easeInOut(p);
  const narrow = size.w < 520;
  const endX = size.w * (narrow ? 0.30 : 0.43);
  const endY = -size.h * (narrow ? 0.30 : 0.06);
  const arc = Math.sin(Math.PI * e) * size.h * 0.22;        // lift on the way out
  hero.style.setProperty("--p", p.toFixed(4));
  clip.style.setProperty("--gx", lerp(0, endX, e).toFixed(1) + "px");
  clip.style.setProperty("--gy", (lerp(0, endY, e) - arc).toFixed(1) + "px");
  clip.style.setProperty("--gr", lerp(-150, 16, e).toFixed(2) + "deg");
  clip.style.setProperty("--gs", lerp(0.72, 1, e).toFixed(3));
  clip.style.setProperty("--clip", (smoothstep(0.22, 0.72, p) * 1400).toFixed(0)); // window edge opens as it passes
  outs.forEach((o) => o.classList.toggle("on", p >= +o.dataset.at));
  if (caret) caret.hidden = p >= 0.18;
  heroCta.classList.toggle("ready", p >= 0.98);
}

function tick() {
  current += (target - current) * 0.16;                     // smoothing toward the scroll position
  if (Math.abs(target - current) < 0.0006) current = target;
  paint(current);
  raf = current === target ? 0 : requestAnimationFrame(tick);
}

function onScroll() {
  target = scrollProgress();
  if (!raf) raf = requestAnimationFrame(tick);
}

function applyMotionPreference() {
  document.documentElement.classList.toggle("rm", reduceMotion());
  measure();
  if (reduceMotion()) {                                      // no choreography: show the end state
    cancelAnimationFrame(raf); raf = 0;
    window.removeEventListener("scroll", onScroll);
    current = target = 1; paint(1);
  } else {
    window.addEventListener("scroll", onScroll, { passive: true });
    current = target = scrollProgress(); paint(current);
  }
}

/* "Scroll to try": glide to the point where the magnifier has fully emerged */
$("#scrollCue").addEventListener("click", () => {
  const end = hero.offsetTop + hero.offsetHeight - window.innerHeight;
  window.scrollTo({ top: end, behavior: reduceMotion() ? "auto" : "smooth" });
});

window.addEventListener("resize", () => { measure(); paint(current); });
motionQuery.addEventListener ? motionQuery.addEventListener("change", applyMotionPreference)
                             : motionQuery.addListener(applyMotionPreference);

/* ================================================================== login links */
$$("[data-login]").forEach((a) => {
  a.setAttribute("href", LOGIN_URL);
  a.addEventListener("click", onNavigateToLogin);
});

/* ================================================================== contact form */
const form = $("#contactForm"), sent = $("#contactSent"), sendBtn = $("#contactBtn");
const MESSAGES = {
  name: "Please enter your name.",
  email: "Please enter a valid email address.",
  topic: "Please choose what this is about.",
  message: "Please write at least 10 characters.",
};

function validate(field) {
  const ok = field.checkValidity() && field.value.trim().length > 0 && (field.name !== "message" || field.value.trim().length >= 10);
  field.setAttribute("aria-invalid", ok ? "false" : "true");
  const err = $(`.err[data-for="${field.name}"]`, form);
  if (err) err.textContent = ok ? "" : MESSAGES[field.name];
  return ok;
}

$$("input, select, textarea", form).forEach((f) => {
  f.addEventListener("blur", () => { if (f.value) validate(f); });
  f.addEventListener("input", () => { if (f.getAttribute("aria-invalid") === "true") validate(f); });
});

form.addEventListener("submit", async (ev) => {
  ev.preventDefault();
  sent.hidden = true;
  const fields = $$("input, select, textarea", form);
  const results = fields.map(validate);
  if (results.includes(false)) { fields[results.indexOf(false)].focus(); return; }
  const data = Object.fromEntries(new FormData(form).entries());
  sendBtn.disabled = true; sendBtn.textContent = "Sending...";
  try {
    if (CONTACT_ENDPOINT) {
      const res = await fetch(CONTACT_ENDPOINT, { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(data) });
      if (!res.ok) { const d = await res.json().catch(() => ({})); throw new Error(d.error || res.statusText); }
    }
    sent.textContent = `Thanks, ${data.name.trim().split(/\s+/)[0]}. Your message about "${data.topic}" has been received.`;
    sent.hidden = false;
    form.reset();
    fields.forEach((f) => f.removeAttribute("aria-invalid"));
  } catch (e) {
    sent.textContent = (e && e.message && !/fetch|network|load failed/i.test(e.message)) ? e.message : "Sorry, the message could not be sent. Please try again in a moment.";
    sent.hidden = false;
  } finally {
    sendBtn.disabled = false; sendBtn.textContent = "Send message";
  }
});

/* ================================================================== legal dialogs */
$$("[data-legal]").forEach((b) => b.addEventListener("click", () => {
  const d = $("#legal-" + b.dataset.legal);
  if (d && d.showModal) d.showModal();
}));
$$("dialog.legal").forEach((d) => d.addEventListener("click", (e) => { if (e.target === d) d.close(); })); // click outside closes

$("#year").textContent = new Date().getFullYear();

/* ================================================================== start */
applyMotionPreference();
window.addEventListener("pageshow", () => document.body.classList.remove("leaving")); // back button after leaving

/* Exposed for integration and debugging: CodeLensLanding.goToLogin(), CodeLensLanding.LOGIN_URL */
window.CodeLensLanding = { LOGIN_URL, goToLogin: () => onNavigateToLogin(), progress: () => current };
