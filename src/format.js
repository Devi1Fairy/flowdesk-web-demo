const date = new Intl.DateTimeFormat('zh-CN', {
  timeZone: 'Asia/Shanghai', month: '2-digit', day: '2-digit',
  hour: '2-digit', minute: '2-digit', hourCycle: 'h23',
})
const short = new Intl.DateTimeFormat('zh-CN', {
  timeZone: 'Asia/Shanghai', hour: '2-digit', minute: '2-digit', hourCycle: 'h23',
})
export const dateLabel = us => us == null ? '—' : date.format(new Date(us / 1000)).replace('/', '月').replace(' ', '日 ')
export const hourLabel = us => short.format(new Date(us / 1000))
export const eventDate = iso => iso ? dateLabel(new Date(iso).getTime() * 1000) : '—'
export const count = value => new Intl.NumberFormat('zh-CN').format(value || 0)
export function bytes(value) {
  if (value < 1024) return value + ' B'
  if (value < 1024 ** 2) return (value / 1024).toFixed(1) + ' KiB'
  if (value < 1024 ** 3) return (value / 1024 ** 2).toFixed(1) + ' MiB'
  return (value / 1024 ** 3).toFixed(2) + ' GiB'
}
