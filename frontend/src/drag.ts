/** Koliko piksela miš mora da se pomeri da bi klik postao prevlačenje. */
const DRAG_THRESHOLD = 4;

/**
 * Prati prevlačenje od pritiska do puštanja. Prevlačenje počinje tek kad se
 * miš pomeri nekoliko piksela, pa klik na vezu u času ostaje klik. Escape ili
 * prekid pokazivača prekidaju prevlačenje. `click` se javlja kad se miš pusti
 * a da prevlačenje nije ni počelo.
 */
export function trackDrag(
  start: { clientX: number; clientY: number },
  handlers: { move: (x: number, y: number) => void; drop: () => void; cancel: () => void; click?: () => void },
): void {
  let started = false;

  function stop() {
    window.removeEventListener("pointermove", onPointerMove);
    window.removeEventListener("pointerup", onPointerUp);
    window.removeEventListener("pointercancel", cancel);
    window.removeEventListener("keydown", onKeyDown);
  }

  function cancel() {
    stop();
    if (started) handlers.cancel();
  }

  function onPointerMove(event: PointerEvent) {
    if (!started && Math.hypot(event.clientX - start.clientX, event.clientY - start.clientY) < DRAG_THRESHOLD) return;
    started = true;
    handlers.move(event.clientX, event.clientY);
  }

  function onPointerUp() {
    stop();
    if (!started) {
      handlers.click?.();
      return;
    }
    // Posle prevlačenja klik ne sme da otvori vezu na kojoj je miš pušten.
    const swallow = (event: MouseEvent) => {
      event.preventDefault();
      event.stopPropagation();
    };
    window.addEventListener("click", swallow, { capture: true, once: true });
    setTimeout(() => window.removeEventListener("click", swallow, { capture: true }), 0);
    handlers.drop();
  }

  function onKeyDown(event: KeyboardEvent) {
    if (event.key === "Escape") cancel();
  }

  window.addEventListener("pointermove", onPointerMove);
  window.addEventListener("pointerup", onPointerUp);
  window.addEventListener("pointercancel", cancel);
  window.addEventListener("keydown", onKeyDown);
}
