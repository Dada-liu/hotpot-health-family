<script setup lang="ts">
import { computed, ref, watch } from "vue";

export interface HighlightBox {
  id: string;
  bbox: number[];
  label?: string;
}

const props = defineProps<{
  url: string;
  widthPt: number;
  heightPt: number;
  boxes?: HighlightBox[];
  activeId?: string | null;
}>();

const emit = defineEmits<{ (event: "error"): void }>();

const failed = ref(false);
const zoom = ref(1);
const rotate = ref(0);

const ZOOM_MIN = 0.5;
const ZOOM_MAX = 3;

watch(
  () => props.url,
  () => {
    failed.value = false;
    zoom.value = 1;
    rotate.value = 0;
  },
);

function clamp(value: number, min: number, max: number): number {
  return Math.min(Math.max(value, min), max);
}

function zoomBy(delta: number) {
  zoom.value = clamp(Math.round((zoom.value + delta) * 10) / 10, ZOOM_MIN, ZOOM_MAX);
}

function turn(delta: number) {
  rotate.value = (rotate.value + delta + 360) % 360;
}

function reset() {
  zoom.value = 1;
  rotate.value = 0;
}

/** bbox 用 PDF 点坐标（左上原点），换算成百分比，随图片与整体缩放/旋转一起变换。 */
const overlayBoxes = computed(() =>
  (props.boxes ?? []).map((item) => {
    const x0 = clamp(item.bbox[0], 0, props.widthPt);
    const y0 = clamp(item.bbox[1], 0, props.heightPt);
    const x1 = clamp(item.bbox[2], x0, props.widthPt);
    const y1 = clamp(item.bbox[3], y0, props.heightPt);
    return {
      ...item,
      style: {
        left: `${(x0 / props.widthPt) * 100}%`,
        top: `${(y0 / props.heightPt) * 100}%`,
        width: `${Math.max(((x1 - x0) / props.widthPt) * 100, 0.6)}%`,
        height: `${Math.max(((y1 - y0) / props.heightPt) * 100, 0.6)}%`,
      },
    };
  }),
);
</script>

<template>
  <div class="pdf-wrap">
    <div class="pdf-controls" role="toolbar" aria-label="查看原文">
      <button class="btn btn--sm" type="button" :disabled="zoom <= ZOOM_MIN" @click="zoomBy(-0.2)">
        缩小
      </button>
      <span class="pdf-controls__zoom">{{ Math.round(zoom * 100) }}%</span>
      <button class="btn btn--sm" type="button" :disabled="zoom >= ZOOM_MAX" @click="zoomBy(0.2)">
        放大
      </button>
      <button class="btn btn--sm" type="button" @click="turn(90)">旋转 90°</button>
      <button class="btn btn--ghost btn--sm" type="button" @click="reset">复位</button>
    </div>

    <div class="pdf-stage">
      <div
        class="pdf-page"
        :style="{
          aspectRatio: `${widthPt} / ${heightPt}`,
          transform: `scale(${zoom}) rotate(${rotate}deg)`,
        }"
        :aria-busy="!failed"
      >
        <img
          v-if="!failed"
          :src="url"
          alt="报告原文这一页"
          class="pdf-page__image"
          @error="
            failed = true;
            emit('error');
          "
        />
        <p v-else class="pdf-page__fallback">这一页暂时打不开，可以稍后重试。</p>

        <span
          v-for="box in overlayBoxes"
          :key="box.id"
          class="pdf-box"
          :class="{ 'is-active': box.id === props.activeId }"
          :style="box.style"
          :title="box.label"
        ></span>
      </div>
    </div>
  </div>
</template>

<style scoped>
.pdf-wrap {
  display: grid;
  gap: 8px;
}

.pdf-controls {
  display: flex;
  align-items: center;
  justify-content: flex-end;
  gap: 6px;
  padding: 0 2px;
}

.pdf-page {
  transform-origin: top center;
  transition: transform 140ms ease-out;
}

.pdf-controls__zoom {
  min-width: 44px;
  font-size: 12px;
  color: var(--ink-3);
  text-align: center;
  font-variant-numeric: tabular-nums;
}
</style>
