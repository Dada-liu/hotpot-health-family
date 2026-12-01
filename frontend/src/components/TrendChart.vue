<script setup lang="ts">
import { computed } from "vue";
import type { AnalyteSeries } from "@/api/types";

const props = defineProps<{ series: AnalyteSeries }>();

const WIDTH = 260;
const HEIGHT = 96;
const PAD = 8;

const values = computed(() => props.series.points.map((point) => point.value_num));

const bounds = computed(() => {
  const all = [...values.value];
  if (props.series.ref_low !== null) all.push(props.series.ref_low);
  if (props.series.ref_high !== null) all.push(props.series.ref_high);
  if (all.length === 0) return { min: 0, max: 1 };
  const min = Math.min(...all);
  const max = Math.max(...all);
  if (max - min < 1e-6) return { min: min - 1, max: max + 1 };
  const pad = (max - min) * 0.15;
  return { min: min - pad, max: max + pad };
});

function x(index: number): number {
  const count = props.series.points.length;
  if (count <= 1) return WIDTH / 2;
  return PAD + (index * (WIDTH - PAD * 2)) / (count - 1);
}

function y(value: number): number {
  const { min, max } = bounds.value;
  return HEIGHT - PAD - ((value - min) / (max - min)) * (HEIGHT - PAD * 2);
}

const line = computed(() =>
  props.series.points.map((point, index) => `${x(index)},${y(point.value_num)}`).join(" "),
);

const band = computed(() => {
  const low = props.series.ref_low;
  const high = props.series.ref_high;
  if (low === null || high === null) return null;
  const top = y(high);
  const bottom = y(low);
  return { y: top, height: Math.max(bottom - top, 1) };
});

const latestFlag = computed(() => props.series.points.at(-1)?.flag ?? "unknown");
</script>

<template>
  <div class="trend">
    <div class="trend__head">
      <span class="trend__name">{{ series.analyte_name }}</span>
      <span class="trend__value" :class="`trend__value--${latestFlag}`">
        {{ series.points.at(-1)?.value_text }}
        <span v-if="series.unit" class="trend__unit">{{ series.unit }}</span>
      </span>
    </div>
    <svg
      class="trend__svg"
      :viewBox="`0 0 ${WIDTH} ${HEIGHT}`"
      role="img"
      :aria-label="`${series.analyte_name} 共 ${series.points.length} 次测量`"
    >
      <rect
        v-if="band"
        x="0"
        :y="band.y"
        :width="WIDTH"
        :height="band.height"
        class="trend__band"
      />
      <polyline :points="line" class="trend__line" />
      <circle
        v-for="(point, index) in series.points"
        :key="`${point.measured_at}-${index}`"
        :cx="x(index)"
        :cy="y(point.value_num)"
        r="3"
        class="trend__dot"
        :class="`trend__dot--${point.flag}`"
      />
    </svg>
    <p class="trend__foot">
      {{ series.points[0].measured_at }} → {{ series.points.at(-1)?.measured_at }}
      <template v-if="band"> · 青色带为参考范围</template>
    </p>
  </div>
</template>
