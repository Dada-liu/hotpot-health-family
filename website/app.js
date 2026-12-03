const sections = [...document.querySelectorAll("main section[id]")];
const navLinks = new Map(
  [...document.querySelectorAll(".site-nav a")].map((link) => [link.getAttribute("href")?.slice(1), link]),
);

if (sections.length && "IntersectionObserver" in window) {
  const spy = new IntersectionObserver(
    (entries) => {
      for (const entry of entries) {
        if (!entry.isIntersecting) continue;
        for (const link of navLinks.values()) link.removeAttribute("aria-current");
        navLinks.get(entry.target.id)?.setAttribute("aria-current", "true");
      }
    },
    { rootMargin: "-30% 0px -60% 0px" },
  );
  for (const section of sections) spy.observe(section);
}
