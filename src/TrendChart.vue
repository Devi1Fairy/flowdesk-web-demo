<script setup>
import { computed, onBeforeUnmount, onMounted, ref, watch } from 'vue'
import { bytes, dateLabel, hourLabel } from './format'

const props = defineProps({ series: { type: Array, required: true } })
const frame = ref()
const canvas = ref()
const active = ref(null)
let observer
const inset = { left: 53, right: 17, top: 12, bottom: 32 }
const selected = computed(() => props.series[active.value])
const upper = computed(() => {
  const peak = Math.max(1, ...props.series.map(item => item.bytes))
  const step = 2 ** Math.floor(Math.log2(peak / 3))
  return Math.ceil(peak / (step * 4)) * step * 4
})

function draw() {
  const host = frame.value
  const element = canvas.value
  if (!host || !element || !host.clientWidth) return
  const width = host.clientWidth
  const height = host.clientHeight
  const dpr = window.devicePixelRatio || 1
  element.width = Math.round(width * dpr)
  element.height = Math.round(height * dpr)
  const ctx = element.getContext('2d')
  ctx.setTransform(dpr, 0, 0, dpr, 0, 0)
  const bottom = height - inset.bottom
  const right = width - inset.right
  const x = index => inset.left + (right - inset.left) * index / Math.max(1, props.series.length - 1)
  const y = value => bottom - (bottom - inset.top) * value / upper.value
  ctx.font = '11px "Segoe UI", sans-serif'
  ctx.lineWidth = 1
  for (let i = 0; i <= 4; i++) {
    const mark = upper.value * i / 4
    const level = y(mark)
    ctx.beginPath()
    ctx.strokeStyle = '#e9eef5'
    ctx.moveTo(inset.left, level)
    ctx.lineTo(right, level)
    ctx.stroke()
    ctx.fillStyle = '#627087'
    ctx.textAlign = 'right'
    ctx.fillText(bytes(mark), inset.left - 8, level + 4)
  }
  if (!props.series.length) return
  const end = props.series.length - 1
  const intervals = Math.min(end, width > 550 ? 6 : 3)
  const labels = Array.from({ length: intervals + 1 }, (_, index) =>
    Math.round(index * end / Math.max(1, intervals)))
  ctx.textAlign = 'center'
  for (const index of labels) ctx.fillText(hourLabel(props.series[index].hour_us), x(index), bottom + 23)
  const trace = () => {
    ctx.moveTo(x(0), y(props.series[0].bytes))
    props.series.slice(1).forEach((point, index) => ctx.lineTo(x(index + 1), y(point.bytes)))
  }
  const gradient = ctx.createLinearGradient(0, inset.top, 0, bottom)
  gradient.addColorStop(0, '#a7c2ff')
  gradient.addColorStop(1, '#edf3ff')
  ctx.beginPath()
  trace()
  ctx.lineTo(x(end), bottom)
  ctx.lineTo(x(0), bottom)
  ctx.closePath()
  ctx.fillStyle = gradient
  ctx.fill()
  ctx.beginPath()
  trace()
  ctx.lineJoin = 'round'
  ctx.lineWidth = 2.5
  ctx.strokeStyle = '#3768f5'
  ctx.stroke()
  if (selected.value) {
    const left = x(active.value)
    const top = y(selected.value.bytes)
    ctx.beginPath()
    ctx.strokeStyle = '#859de8'
    ctx.lineWidth = 1
    ctx.setLineDash([4, 4])
    ctx.moveTo(left, inset.top)
    ctx.lineTo(left, bottom)
    ctx.stroke()
    ctx.setLineDash([])
    ctx.beginPath()
    ctx.arc(left, top, 4.5, 0, 2 * Math.PI)
    ctx.fillStyle = '#3768f5'
    ctx.fill()
    ctx.strokeStyle = '#fff'
    ctx.lineWidth = 2
    ctx.stroke()
  }
}

function hover(event) {
  const bounds = frame.value.getBoundingClientRect()
  const fraction = (event.clientX - bounds.left - inset.left) / (bounds.width - inset.left - inset.right)
  active.value = Math.max(0, Math.min(props.series.length - 1, Math.round(fraction * (props.series.length - 1))))
}
watch(() => props.series, () => { active.value = null; draw() })
watch(active, draw)
onMounted(() => {
  observer = new ResizeObserver(draw)
  observer.observe(frame.value)
})
onBeforeUnmount(() => observer?.disconnect())
</script>

<template>
  <div ref="frame" class="chart-frame" @pointermove="hover" @pointerleave="active = null">
    <canvas ref="canvas" role="img" aria-label="按流结束时间聚合的每小时双向流量折线图"></canvas>
    <span v-if="selected" class="chart-tooltip">{{ dateLabel(selected.hour_us) }} · {{ bytes(selected.bytes) }}</span>
  </div>
</template>
