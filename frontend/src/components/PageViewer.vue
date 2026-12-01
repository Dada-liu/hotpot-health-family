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

watch(
  () => props.url,
  () => {
    failed.value = false;
  },
);

function clamp(value: number, min: number, max: number): number {
  return Math.min(Math.max(value, min), max);
}

/** bbox 用 PDF 点坐标（左上原点），换算成百分比，随图片宽度自适应。 */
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
  <div class="pdf-stage">
    <div
      class="pdf-page"
      :style="{ aspectRatio: `${widthPt} / ${heightPt}` }"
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
</template>
