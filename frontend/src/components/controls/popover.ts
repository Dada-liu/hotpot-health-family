import { nextTick, onBeforeUnmount, ref, watch, type Ref } from "vue";

/**
 * 弹层定位与关闭逻辑，供 AppSelect / AppDateField / AppCombobox 共用。
 * 面板用 position:fixed 渲染在组件内联位置：不受 .dialog__body 的 overflow 裁剪，
 * 也随 <dialog> 处于 top layer，不需要 teleport。
 * 外点、Esc、滚动、缩放时关闭；Esc 关闭后焦点还给触发元素。
 */
export function usePopover(root: Ref<HTMLElement | null>, options?: { minWidth?: number }) {
  const open = ref(false);
  const panelStyle = ref<Record<string, string>>({});
  const minWidth = options?.minWidth ?? 200;

  function update() {
    const trigger = root.value?.querySelector<HTMLElement>("[data-popover-trigger]");
    if (!trigger) return;
    const rect = trigger.getBoundingClientRect();
    const vw = window.innerWidth;
    const vh = window.innerHeight;
    const width = Math.min(Math.max(rect.width, minWidth), vw - 24);
    const left = Math.min(Math.max(12, rect.left), Math.max(12, vw - width - 12));
    const below = vh - rect.bottom;
    const up = below < 260 && rect.top > below;
    panelStyle.value = {
      left: `${left}px`,
      width: `${width}px`,
      ...(up
        ? { top: "auto", bottom: `${vh - rect.top + 6}px` }
        : { top: `${rect.bottom + 6}px`, bottom: "auto" }),
    };
  }

  function show() {
    open.value = true;
  }

  function hide() {
    open.value = false;
  }

  function onPointerDown(event: PointerEvent) {
    const target = event.target as Node | null;
    if (root.value && target && root.value.contains(target)) return;
    hide();
  }

  function onKeydown(event: KeyboardEvent) {
    if (event.key !== "Escape") return;
    // 阻止 Esc 继续冒泡成 <dialog> 的 cancel：只关弹层，不关对话框
    event.preventDefault();
    event.stopPropagation();
    hide();
    root.value?.querySelector<HTMLElement>("[data-popover-trigger]")?.focus();
  }

  function onScroll(event: Event) {
    // 面板自身的 overflow 滚动（target 在 root 内）不关闭；页面/弹窗主体滚动才关闭
    const target = event.target as Node | null;
    if (root.value && target && root.value.contains(target)) return;
    hide();
  }

  function onResize() {
    hide();
  }

  function detach() {
    document.removeEventListener("pointerdown", onPointerDown, true);
    document.removeEventListener("keydown", onKeydown, true);
    window.removeEventListener("scroll", onScroll, true);
    window.removeEventListener("resize", onResize);
  }

  watch(open, (value) => {
    detach();
    if (!value) return;
    document.addEventListener("pointerdown", onPointerDown, true);
    document.addEventListener("keydown", onKeydown, true);
    window.addEventListener("scroll", onScroll, true);
    window.addEventListener("resize", onResize);
    void nextTick(update);
  });

  onBeforeUnmount(detach);

  return { open, panelStyle, show, hide };
}
