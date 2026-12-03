<script setup lang="ts">
import { computed, nextTick, ref, useId } from "vue";
import AppNumberField from "./AppNumberField.vue";
import { usePopover } from "./popover";

const props = withDefaults(
  defineProps<{
    withTime?: boolean;
    min?: string;
    max?: string;
    placeholder?: string;
    disabled?: boolean;
    invalid?: boolean;
    id?: string;
  }>(),
  {
    withTime: false,
    min: undefined,
    max: undefined,
    placeholder: "选择日期",
    disabled: false,
    invalid: false,
    id: undefined,
  },
);

// 模型值：date 模式为 YYYY-MM-DD，withTime 为 YYYY-MM-DDTHH:mm（本地时间）
const model = defineModel<string>({ default: "" });

const WEEKDAYS = ["一", "二", "三", "四", "五", "六", "日"];

const uid = useId();
const root = ref<HTMLElement | null>(null);
const { open, panelStyle, show, hide } = usePopover(root, { minWidth: 308 });

function pad(value: number): string {
  return String(value).padStart(2, "0");
}

function fmtDate(date: Date): string {
  return `${date.getFullYear()}-${pad(date.getMonth() + 1)}-${pad(date.getDate())}`;
}

function parseModel(value: string): { date: Date; hour: number; minute: number } | null {
  const match = /^(\d{4})-(\d{2})-(\d{2})(?:T(\d{2}):(\d{2}))?$/.exec(value);
  if (!match) return null;
  const date = new Date(Number(match[1]), Number(match[2]) - 1, Number(match[3]));
  if (Number.isNaN(date.getTime())) return null;
  return { date, hour: Number(match[4] ?? 9), minute: Number(match[5] ?? 0) };
}

const selected = computed(() => (model.value ? parseModel(model.value) : null));
const todayKey = fmtDate(new Date());

const viewYear = ref(new Date().getFullYear());
const viewMonth = ref(new Date().getMonth());
const focusDate = ref(new Date());
const focusKey = computed(() => fmtDate(focusDate.value));

const displayText = computed(() => {
  if (!selected.value) return "";
  const base = fmtDate(selected.value.date);
  if (!props.withTime) return base;
  return `${base} ${pad(selected.value.hour)}:${pad(selected.value.minute)}`;
});

interface DayCell {
  date: Date;
  key: string;
  inMonth: boolean;
  disabled: boolean;
}

function isDisabledDay(key: string): boolean {
  if (props.min && key < props.min) return true;
  if (props.max && key > props.max) return true;
  return false;
}

const cells = computed<DayCell[]>(() => {
  const first = new Date(viewYear.value, viewMonth.value, 1);
  const startOffset = (first.getDay() + 6) % 7; // 周一开头
  const start = new Date(viewYear.value, viewMonth.value, 1 - startOffset);
  return Array.from({ length: 42 }, (_, index) => {
    const date = new Date(start.getFullYear(), start.getMonth(), start.getDate() + index);
    const key = fmtDate(date);
    return { date, key, inMonth: date.getMonth() === viewMonth.value, disabled: isDisabledDay(key) };
  });
});

function emitDate(date: Date, hour?: number, minute?: number) {
  if (!props.withTime) {
    model.value = fmtDate(date);
    return;
  }
  const h = hour ?? selected.value?.hour ?? 9;
  const m = minute ?? selected.value?.minute ?? 0;
  model.value = `${fmtDate(date)}T${pad(h)}:${pad(m)}`;
}

function pick(cell: DayCell) {
  if (cell.disabled) return;
  emitDate(cell.date);
  focusDate.value = cell.date;
  if (!props.withTime) {
    hide();
    root.value?.querySelector<HTMLElement>("[data-popover-trigger]")?.focus();
  }
}

function clear() {
  model.value = "";
  hide();
  root.value?.querySelector<HTMLElement>("[data-popover-trigger]")?.focus();
}

function pickToday() {
  const now = new Date();
  const key = fmtDate(now);
  if (isDisabledDay(key)) return;
  emitDate(now, now.getHours(), now.getMinutes());
  if (!props.withTime) {
    hide();
    root.value?.querySelector<HTMLElement>("[data-popover-trigger]")?.focus();
  }
}

function closePanel() {
  hide();
  root.value?.querySelector<HTMLElement>("[data-popover-trigger]")?.focus();
}

const hourModel = computed<number>({
  get: () => selected.value?.hour ?? 9,
  set: (value) => emitDate(selected.value?.date ?? new Date(), value, selected.value?.minute ?? 0),
});

const minuteModel = computed<number>({
  get: () => selected.value?.minute ?? 0,
  set: (value) => emitDate(selected.value?.date ?? new Date(), selected.value?.hour ?? 9, value),
});

function shiftMonth(delta: number) {
  const next = new Date(viewYear.value, viewMonth.value + delta, 1);
  viewYear.value = next.getFullYear();
  viewMonth.value = next.getMonth();
}

function focusDay(date: Date) {
  focusDate.value = date;
  if (date.getMonth() !== viewMonth.value || date.getFullYear() !== viewYear.value) {
    viewYear.value = date.getFullYear();
    viewMonth.value = date.getMonth();
  }
  void nextTick(() => {
    root.value?.querySelector<HTMLElement>(`[data-date="${fmtDate(date)}"]`)?.focus();
  });
}

const DAY_DELTA: Record<string, number> = {
  ArrowLeft: -1,
  ArrowRight: 1,
  ArrowUp: -7,
  ArrowDown: 7,
};

function onDayKeydown(event: KeyboardEvent, cell: DayCell) {
  if (event.key in DAY_DELTA) {
    event.preventDefault();
    focusDay(new Date(cell.date.getFullYear(), cell.date.getMonth(), cell.date.getDate() + DAY_DELTA[event.key]));
    return;
  }
  if (event.key === "PageUp" || event.key === "PageDown") {
    event.preventDefault();
    focusDay(
      new Date(
        cell.date.getFullYear(),
        cell.date.getMonth() + (event.key === "PageDown" ? 1 : -1),
        cell.date.getDate(),
      ),
    );
  }
}

function showPanel() {
  const base = selected.value?.date ?? new Date();
  focusDate.value = base;
  viewYear.value = base.getFullYear();
  viewMonth.value = base.getMonth();
  show();
  void nextTick(() => {
    root.value?.querySelector<HTMLElement>(`[data-date="${focusKey.value}"]`)?.focus();
  });
}

function onTriggerKeydown(event: KeyboardEvent) {
  if (event.key === "ArrowDown" || event.key === "Enter" || event.key === " ") {
    event.preventDefault();
    if (!open.value) showPanel();
  }
}
</script>

<template>
  <div ref="root" class="app-date">
    <button
      :id="id"
      type="button"
      class="input app-date__trigger"
      :disabled="disabled"
      aria-haspopup="dialog"
      :aria-expanded="open"
      :aria-invalid="invalid ? 'true' : undefined"
      data-popover-trigger
      @click="open ? closePanel() : showPanel()"
      @keydown="onTriggerKeydown"
    >
      <span
        class="app-date__value"
        :class="{ 'app-date__value--placeholder': !displayText }"
      >
        {{ displayText || placeholder }}
      </span>
      <svg
        class="app-date__icon"
        viewBox="0 0 16 16"
        width="16"
        height="16"
        aria-hidden="true"
      >
        <rect x="1.5" y="2.5" width="13" height="12" rx="2" fill="none" stroke="currentColor" stroke-width="1.4" />
        <path d="M1.5 6h13M5 1v3M11 1v3" fill="none" stroke="currentColor" stroke-width="1.4" stroke-linecap="round" />
      </svg>
    </button>

    <div v-if="open" class="app-date__panel" :style="panelStyle" role="dialog" aria-label="选择日期">
      <div class="app-date__head">
        <button type="button" class="app-date__nav" aria-label="上个月" @click="shiftMonth(-1)">
          ‹
        </button>
        <p class="app-date__month" aria-live="polite">{{ viewYear }} 年 {{ viewMonth + 1 }} 月</p>
        <button type="button" class="app-date__nav" aria-label="下个月" @click="shiftMonth(1)">
          ›
        </button>
      </div>

      <div class="app-date__weekdays" aria-hidden="true">
        <span v-for="day in WEEKDAYS" :key="day">{{ day }}</span>
      </div>

      <div class="app-date__grid">
        <button
          v-for="cell in cells"
          :key="cell.key"
          type="button"
          class="app-date__day"
          :class="{
            'app-date__day--outside': !cell.inMonth,
            'app-date__day--selected': selected && fmtDate(selected.date) === cell.key,
            'app-date__day--today': cell.key === todayKey,
            'app-date__day--disabled': cell.disabled,
          }"
          :data-date="cell.key"
          :tabindex="cell.key === focusKey ? 0 : -1"
          :aria-disabled="cell.disabled"
          :aria-label="cell.key"
          @click="pick(cell)"
          @focus="focusDate = cell.date"
          @keydown="onDayKeydown($event, cell)"
        >
          {{ cell.date.getDate() }}
        </button>
      </div>

      <div v-if="withTime" class="app-date__time">
        <span class="app-date__time-label">时间</span>
        <AppNumberField v-model="hourModel" :min="0" :max="23" aria-label="小时" />
        <span class="app-date__time-sep">:</span>
        <AppNumberField v-model="minuteModel" :min="0" :max="59" :step="5" aria-label="分钟" />
      </div>

      <div class="app-date__foot">
        <button type="button" class="btn btn--ghost btn--sm" @click="clear">清空</button>
        <button type="button" class="btn btn--ghost btn--sm" @click="pickToday">今天</button>
        <button
          v-if="withTime"
          type="button"
          class="btn btn--primary btn--sm"
          @click="closePanel"
        >
          完成
        </button>
      </div>
    </div>
  </div>
</template>

<style scoped>
.app-date {
  position: relative;
}

.app-date__trigger {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 8px;
  cursor: pointer;
  text-align: left;
}

.app-date__trigger:disabled {
  cursor: not-allowed;
}

.app-date__value {
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
  font-variant-numeric: tabular-nums;
}

.app-date__value--placeholder {
  color: var(--ink-3);
}

.app-date__icon {
  flex: 0 0 auto;
  color: var(--ink-3);
}

.app-date__panel {
  position: fixed;
  z-index: 40;
  max-height: calc(100vh - 24px);
  overflow-y: auto;
  padding: 12px;
  background: var(--surface);
  border: 1px solid var(--line-strong);
  border-radius: var(--radius-md);
  box-shadow: var(--shadow-pop);
}

.app-date__head {
  display: flex;
  align-items: center;
  justify-content: space-between;
  margin-bottom: 8px;
}

.app-date__month {
  font-size: 14px;
  font-weight: 600;
  color: var(--ink);
  font-variant-numeric: tabular-nums;
}

.app-date__nav {
  width: 36px;
  height: 36px;
  border: none;
  border-radius: var(--radius-sm);
  background: transparent;
  color: var(--ink-2);
  font-size: 18px;
  line-height: 1;
  cursor: pointer;
}

.app-date__nav:hover {
  background: #f2f4f6;
  color: var(--ink);
}

.app-date__weekdays {
  display: grid;
  grid-template-columns: repeat(7, 1fr);
  margin-bottom: 4px;
  font-size: 12px;
  color: var(--ink-3);
  text-align: center;
}

.app-date__grid {
  display: grid;
  grid-template-columns: repeat(7, 1fr);
  gap: 2px;
}

.app-date__day {
  min-height: 36px;
  border: none;
  border-radius: var(--radius-sm);
  background: transparent;
  color: var(--ink);
  font-size: 14px;
  font-variant-numeric: tabular-nums;
  cursor: pointer;
}

.app-date__day:hover {
  background: #f2f4f6;
}

.app-date__day--outside {
  color: var(--ink-3);
}

.app-date__day--today {
  box-shadow: inset 0 0 0 1px var(--brand);
}

.app-date__day--selected {
  background: var(--brand);
  color: #fff;
}

.app-date__day--selected:hover {
  background: var(--brand-hover);
}

.app-date__day--disabled {
  color: var(--ink-3);
  opacity: 0.45;
  cursor: default;
}

.app-date__day--disabled:hover {
  background: transparent;
}

.app-date__time {
  display: flex;
  align-items: center;
  gap: 8px;
  margin-top: 12px;
  padding-top: 12px;
  border-top: 1px solid var(--line);
}

.app-date__time-label {
  font-size: 13px;
  color: var(--ink-2);
}

.app-date__time-sep {
  color: var(--ink-3);
}

.app-date__foot {
  display: flex;
  justify-content: flex-end;
  gap: 4px;
  margin-top: 12px;
  padding-top: 8px;
  border-top: 1px solid var(--line);
}
</style>
