// Landing page motion: the nav turns solid on scroll, the phone in "How it works" follows the
// step in view, and the big HAAN stamp lands when the trust section arrives. Without this file
// the page still reads top to bottom.
"use strict";

document.documentElement.classList.add("js");

const nav = document.getElementById("nav");
const onScroll = () => nav.classList.toggle("scrolled", window.scrollY > 8);
window.addEventListener("scroll", onScroll, { passive: true });
onScroll();

const phone = document.getElementById("phone");
const steps = [...document.querySelectorAll(".step")];
if (phone && steps.length && "IntersectionObserver" in window) {
  const show = (step) => {
    steps.forEach((s) => s.classList.toggle("active", s === step));
    phone.dataset.step = step.dataset.step;
  };
  show(steps[0]);
  // Watch each step's text, not its full-screen box, so the phone changes when the words do.
  const watch = new IntersectionObserver(
    (entries) => entries.forEach((e) => e.isIntersecting && show(e.target.closest(".step"))),
    // On a phone the pinned phone covers the top of the screen, so read the step below it.
    { rootMargin: matchMedia("(max-width: 760px)").matches ? "-62% 0px -28% 0px" : "-45% 0px -45% 0px" },
  );
  steps.forEach((s) => watch.observe(s.querySelector(".step-in") || s));
} else {
  steps.forEach((s) => s.classList.add("active"));
}

const stamp = document.querySelector(".big-stamp");
if (stamp && "IntersectionObserver" in window) {
  const land = new IntersectionObserver(([e]) => {
    if (e.isIntersecting) { stamp.classList.add("in"); land.disconnect(); }
  }, { threshold: 0.6 });
  land.observe(stamp);
} else if (stamp) {
  stamp.classList.add("in");
}

// The demo video: the poster is a plain link to YouTube; with this script the video plays in
// place instead, from youtube-nocookie.com, and nothing loads from YouTube before the click.
document.querySelectorAll(".player-poster[data-youtube]").forEach((poster) => {
  poster.addEventListener("click", (event) => {
    event.preventDefault();
    const id = encodeURIComponent(poster.dataset.youtube);
    const frame = document.createElement("iframe");
    frame.src = `https://www.youtube-nocookie.com/embed/${id}?autoplay=1&rel=0`;
    frame.title = "Munshi demo video";
    frame.allow = "autoplay; encrypted-media; picture-in-picture; fullscreen";
    frame.allowFullscreen = true;
    poster.replaceWith(frame);
  });
});
