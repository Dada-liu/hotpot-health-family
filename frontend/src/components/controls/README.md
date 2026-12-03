# controls — 自定义表单控件

替代浏览器原生渲染的表单控件（下拉、日期、数字步进、复选、文件选择、输入建议），保证全站外观一致、键盘可用、不被对话框裁剪。

## 控件清单

| 组件 | 替代 | 说明 |
| --- | --- | --- |
| `AppSelect.vue` | `<select>` | button + listbox；↑↓/Enter/Esc/Home/End，点外部关闭，选中高亮 |
| `AppDateField.vue` | `type="date"` / `type="datetime-local"` | 自绘日历；点击标题可切换年/月网格；`startView="month"` 先选年月；`withTime` 时带时/分步进；支持 min/max、清空、今天；日历内方向键移动、PageUp/PageDown 翻月 |
| `AppNumberField.vue` | `type="number"` | 文本输入（inputmode=decimal）+ 减/加按钮；min/max/step 夹取；失焦或回车提交 |
| `AppCheckbox.vue` | `type="checkbox"` | 20px 方形勾选框，选中为品牌色 + 勾；原生 input 隐藏但保留键盘与读屏语义 |
| `AppFilePicker.vue` | `type="file"` | 拖放区 + 自定义按钮；显示文件名/大小、可清除；按 `accept` 与 `maxSize` 前端校验 |
| `AppCombobox.vue` | `<datalist>` | 输入过滤建议列表，可自由输入，↑↓/Enter 选择 |

## 共用约定

- `popover.ts`：弹层定位与关闭。面板 `position: fixed` 按触发点定位，不被 `.dialog__body` 的 overflow 裁剪；外点、Esc、窗口缩放时关闭；页面/弹窗主体滚动时关闭，但面板自身滚动（事件 target 在组件 root 内）不关闭；Esc 只关弹层不关对话框。
- 所有控件支持 `v-model`，触发元素可通过 `id` 与外部 `<label for>` 关联。
- 视觉只引用 `styles.css` 的设计 token，不写死色值。
- 允许组件内部保留隐藏的原生 input（复选、文件）承担可访问性；用户可见部分必须是自定义外观。

## 使用

```vue
<AppSelect v-model="form.sex" :options="SEX_OPTIONS" id="member-sex" />
<AppDateField v-model="form.birth_date" :max="today" start-view="month" id="member-birth" />
<AppDateField v-model="form.start" with-time id="reminder-start" />
<AppNumberField v-model="form.interval" :min="1" :max="12" id="reminder-interval" />
<AppCheckbox v-model="form.is_minor">未满 14 周岁</AppCheckbox>
<AppFilePicker v-model="file" accept=".pdf,.jpg,.png,application/pdf,image/jpeg,image/png" :max-size="25 * 1024 * 1024" />
<AppCombobox v-model="form.relation" :options="RELATIONS" id="member-relation" />
```
