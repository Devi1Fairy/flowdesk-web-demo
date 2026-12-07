<script setup>
import { computed, nextTick, onMounted, ref } from 'vue'
import TrendChart from './TrendChart.vue'
import { previewApi } from './preview'
import { bytes, count, dateLabel, eventDate } from './format'

const nav = [
  { id: 'overview', title: '流量概览', icon: '▥' },
  { id: 'flows', title: '流量明细', icon: '≡' },
  { id: 'alerts', title: '告警记录', icon: '◇' },
  { id: 'imports', title: '数据导入', icon: '↥' },
]
const colors = { TCP: '#3768f5', UDP: '#24b8a7', ICMP: '#f3ae54' }
const view = ref('overview')
const hours = ref(24)
const overview = ref(null)
const flowPage = ref({ items: [], page: 1, pages: 1, total: 0 })
const protocol = ref('')
const query = ref('')
const submittedQuery = ref('')
const status = ref('')
const alerts = ref([])
const imports = ref([])
const busy = ref(false)
const error = ref('')
const toast = ref('')
const file = ref(null)
const fileInput = ref()
const drag = ref(false)
const uploading = ref(false)
const importResult = ref(null)
const importError = ref('')
const selected = ref(null)
const modal = ref()
const noteInput = ref()
const note = ref('')
const ackError = ref('')
const saving = ref(false)
let controller
const staticPreview = import.meta.env.MODE === 'pages'
const sampleHref = staticPreview ? import.meta.env.BASE_URL + 'sample.csv' : '/api/sample.csv'

const pageTitle = computed(() => nav.find(item => item.id === view.value).title)
const metric = computed(() => overview.value?.metrics || { flows: 0, bytes: 0, endpoints_a: 0, pending: 0 })
const protocolMix = computed(() => {
  if (!metric.value.bytes) return []
  return overview.value.protocols.map(item => ({ ...item, share: 100 * item.bytes / metric.value.bytes }))
})
const donut = computed(() => {
  if (!protocolMix.value.length) return '#e9eef6'
  if (protocolMix.value.length === 1) return colors[protocolMix.value[0].protocol]
  let total = 0
  const stops = protocolMix.value.map(item => {
    const start = total
    total += item.share
    return colors[item.protocol] + ' ' + start + '% ' + total + '%'
  })
  return 'conic-gradient(' + stops.join(',') + ')'
})
const cardItems = computed(() => [
  { name: '流记录', number: count(metric.value.flows), detail: '所选时间段内的双向流', icon: '≋', theme: 'blue' },
  { name: '双向流量', number: bytes(metric.value.bytes), detail: '按线上字节数计', icon: '↕', theme: 'teal' },
  { name: 'A 端 IP', number: count(metric.value.endpoints_a), detail: '流记录端点 A 去重', icon: '⌘', theme: 'purple' },
  { name: '待处理告警', number: count(metric.value.pending), detail: '单流达到 5 MiB 触发', icon: '◇', theme: 'orange' },
])

async function api(path, options) {
  if (staticPreview) return previewApi(path, options)
  const response = await fetch(path, options)
  const data = await response.json().catch(() => ({}))
  if (!response.ok) throw new Error(data.error || '请求失败（HTTP ' + response.status + '）')
  return data
}

async function refresh(page = 1) {
  controller?.abort()
  controller = new AbortController()
  const current = controller
  busy.value = true
  error.value = ''
  try {
    const options = { signal: current.signal }
    const tasks = [api('/api/overview?hours=' + hours.value, options)]
    if (view.value === 'overview' || view.value === 'flows') {
      const params = new URLSearchParams({ page })
      if (view.value === 'flows') {
        params.set('protocol', protocol.value)
        params.set('q', submittedQuery.value)
      }
      tasks.push(api('/api/flows?' + params, options))
    } else if (view.value === 'alerts') {
      tasks.push(api('/api/alerts?status=' + status.value, options))
    } else {
      tasks.push(api('/api/imports', options))
    }
    const [nextOverview, data] = await Promise.all(tasks)
    if (current !== controller) return
    overview.value = nextOverview
    if (view.value === 'overview' || view.value === 'flows') flowPage.value = data
    else if (view.value === 'alerts') alerts.value = data.items
    else imports.value = data.items
  } catch (err) {
    if (current === controller && err.name !== 'AbortError') error.value = err.message
  } finally {
    if (current === controller) busy.value = false
  }
}

function selectView() {
  const id = location.hash.slice(1)
  view.value = nav.some(item => item.id === id) ? id : 'overview'
  toast.value = ''
  refresh()
}

function searchFlows() {
  submittedQuery.value = query.value.trim()
  refresh()
}

function selectFile(chosen) {
  file.value = chosen || null
  importResult.value = null
  importError.value = ''
}

async function upload() {
  if (!file.value || uploading.value) return
  const body = new FormData()
  body.append('file', file.value, file.value.name)
  uploading.value = true
  importError.value = ''
  importResult.value = null
  try {
    importResult.value = await api('/api/imports', { method: 'POST', body })
    file.value = null
    if (fileInput.value) fileInput.value.value = ''
    await refresh()
  } catch (err) {
    importError.value = err.message
    if (fileInput.value) fileInput.value.value = ''
  } finally {
    uploading.value = false
  }
}

async function openAlert(alert) {
  selected.value = alert
  note.value = ''
  ackError.value = ''
  await nextTick()
  modal.value.showModal()
  noteInput.value.focus()
}

async function acknowledge() {
  if (saving.value) return
  saving.value = true
  ackError.value = ''
  try {
    await api('/api/alerts/' + selected.value.id, {
      method: 'PATCH',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ status: 'acknowledged', note: note.value }),
    })
    modal.value.close()
    toast.value = '告警已确认，处置备注已保存。'
    await refresh()
  } catch (err) {
    ackError.value = err.message
  } finally {
    saving.value = false
  }
}

onMounted(() => {
  window.addEventListener('hashchange', selectView)
  selectView()
})
</script>

<template>
  <div class="shell">
    <aside class="sidebar">
      <a class="brand" href="#overview" aria-label="FlowDesk 首页">
        <span class="brand-mark" aria-hidden="true"><i></i><i></i><i></i></span>
        <span><strong>FlowDesk</strong><small>网络流量控制台</small></span>
      </a>
      <nav class="nav" aria-label="主导航">
        <a v-for="item in nav" :key="item.id" :href="'#' + item.id" :aria-current="item.id === view ? 'page' : undefined">
          <span class="nav-icon" aria-hidden="true">{{ item.icon }}</span>{{ item.title }}
        </a>
      </nav>
      <div class="sidebar-status"><i></i><span>{{ staticPreview ? '在线预览 · 合成数据' : '本地演示环境' }}</span></div>
    </aside>
    <div class="workspace">
      <header class="top">
        <div class="breadcrumb">工作台 <span>/</span> <strong>{{ pageTitle }}</strong></div>
        <div class="top-actions">
          <span class="data-status"><i></i>{{ staticPreview ? '合成样例数据' : '本地数据源' }}</span>
          <a class="button primary" href="#imports"><span aria-hidden="true">{{ staticPreview ? '↓' : '↑' }}</span> {{ staticPreview ? '样例 CSV' : '导入 CSV' }}</a>
        </div>
      </header>
      <main class="content" :aria-busy="busy">
        <section class="heading">
          <div>
            <h1>{{ pageTitle }}</h1>
            <p v-if="view === 'overview'">按流结束时间统计双向流量 · 北京时间</p>
            <p v-else-if="view === 'flows'">按协议和端点 IP 查找已入库的双向流记录</p>
            <p v-else-if="view === 'alerts'">单流达到 5 MiB 记为关注，达到 10 MiB 记为高优先级<span v-if="staticPreview"> · 告警确认可在本地版演示</span></p>
            <p v-else>{{ staticPreview ? '下载样例 CSV，在本地完整版体验导入与入库' : '导入 netflow-analyzer 双向流 CSV，表头和字段通过校验后入库' }}</p>
          </div>
          <div v-if="view === 'overview'" class="heading-actions">
            <span v-if="overview?.latest_us" class="updated">更新至 {{ dateLabel(overview.latest_us) }}</span>
            <label class="sr-only" for="range">时间范围</label>
            <select id="range" v-model="hours" @change="refresh()">
              <option :value="24">最近 24 小时</option><option :value="12">最近 12 小时</option><option :value="6">最近 6 小时</option>
            </select>
          </div>
        </section>
        <div v-if="error" class="feedback danger" role="alert">
          {{ error }} <button class="text-button" @click="refresh()">重试</button>
        </div>
        <div v-if="toast" class="feedback success" role="status">{{ toast }}</div>

        <template v-if="view === 'overview'">
          <div class="stats">
            <article v-for="card in cardItems" :key="card.name" class="card stat">
              <span class="stat-icon" :class="card.theme" aria-hidden="true">{{ card.icon }}</span>
              <div class="stat-name">{{ card.name }}</div>
              <strong>{{ overview ? card.number : '—' }}</strong>
              <small>{{ card.detail }}</small>
            </article>
          </div>
          <div class="charts">
            <section class="card trend">
              <div class="card-head"><div><h2>流量趋势</h2><p>每小时线上字节数</p></div><span class="chart-key"><i></i>双向合计</span></div>
              <TrendChart :series="overview?.series || []" />
            </section>
            <section class="card protocols">
              <div class="card-head"><div><h2>协议分布</h2><p>按字节数占比</p></div></div>
              <div class="protocol-body">
                <div class="donut" :style="{ background: donut }" aria-hidden="true">
                  <div><b>{{ protocolMix.length }}</b><small>种协议</small></div>
                </div>
                <ul class="protocol-list">
                  <li v-for="item in protocolMix" :key="item.protocol">
                    <i :style="{ background: colors[item.protocol] }"></i><span>{{ item.protocol }}</span><strong>{{ item.share.toFixed(1) }}%</strong>
                  </li>
                  <li v-if="!protocolMix.length"><span>暂无数据</span></li>
                </ul>
              </div>
            </section>
          </div>
        </template>

        <section v-if="view === 'overview' || view === 'flows'" class="card table-card">
          <div class="card-head">
            <div><h2>{{ view === 'overview' ? '最新流记录' : '全部流记录' }}</h2>
              <p v-if="view === 'flows'">共 {{ count(flowPage.total) }} 条匹配记录</p></div>
            <a v-if="view === 'overview'" class="text-button" href="#flows">查看全部 <span aria-hidden="true">→</span></a>
            <form v-else class="filters" @submit.prevent="searchFlows">
              <label class="sr-only" for="ip-query">端点 IP</label>
              <input id="ip-query" v-model="query" placeholder="搜索端点 IP" maxlength="64" />
              <label class="sr-only" for="protocol">协议</label>
              <select id="protocol" v-model="protocol" @change="refresh()">
                <option value="">全部协议</option><option>TCP</option><option>UDP</option><option>ICMP</option>
              </select>
              <button class="button secondary" type="submit">搜索</button>
            </form>
          </div>
          <div class="table-wrap">
            <table>
              <thead><tr><th>协议</th><th>端点 A</th><th>端点 B</th><th class="numeric">包数</th><th class="numeric">双向流量</th><th class="numeric">结束时间</th></tr></thead>
              <tbody>
                <tr v-for="row in (view === 'overview' ? flowPage.items.slice(0, 5) : flowPage.items)" :key="row.id">
                  <td><span class="protocol-badge" :class="row.protocol.toLowerCase()">{{ row.protocol }}</span></td>
                  <td><span class="ip">{{ row.a_ip }}</span><span v-if="row.a_port" class="port">:{{ row.a_port }}</span></td>
                  <td><span class="ip">{{ row.b_ip }}</span><span v-if="row.b_port" class="port">:{{ row.b_port }}</span></td>
                  <td class="numeric">{{ count(row.a_packets + row.b_packets) }}</td>
                  <td class="numeric">{{ bytes(row.a_bytes + row.b_bytes) }}</td>
                  <td class="numeric muted">{{ dateLabel(row.last_us) }}</td>
                </tr>
                <tr v-if="!flowPage.items.length"><td colspan="6" class="empty">{{ busy ? '正在读取流记录…' : '暂无匹配记录' }}</td></tr>
              </tbody>
            </table>
          </div>
          <div v-if="view === 'flows'" class="pagination">
            <button class="button secondary" :disabled="flowPage.page <= 1 || busy" @click="refresh(flowPage.page - 1)">上一页</button>
            <span>第 {{ flowPage.page }} / {{ flowPage.pages }} 页</span>
            <button class="button secondary" :disabled="flowPage.page >= flowPage.pages || busy" @click="refresh(flowPage.page + 1)">下一页</button>
          </div>
        </section>

        <section v-if="view === 'alerts'" class="card table-card">
          <div class="card-head">
            <div><h2>流量告警</h2><p>最多显示最近 100 条匹配记录</p></div>
            <label class="sr-only" for="status">告警状态</label>
            <select id="status" v-model="status" @change="refresh()">
              <option value="">全部状态</option><option value="pending">待处理</option><option value="acknowledged">已确认</option>
            </select>
          </div>
          <div class="table-wrap">
            <table>
              <thead><tr><th>优先级</th><th>端点 A → 端点 B</th><th>流量</th><th>结束时间</th><th>状态与备注</th><th v-if="!staticPreview">操作</th></tr></thead>
              <tbody>
                <tr v-for="alert in alerts" :key="alert.id">
                  <td><span class="protocol-badge" :class="alert.severity">{{ alert.severity === 'critical' ? '高优先级' : '关注' }}</span></td>
                  <td><span class="ip">{{ alert.a_ip }} <span class="muted">→</span> {{ alert.b_ip }}</span></td>
                  <td>{{ bytes(alert.bytes) }}</td><td class="muted">{{ dateLabel(alert.last_us) }}</td>
                  <td><span :class="['protocol-badge', alert.status === 'pending' ? 'warning' : 'udp']">{{ alert.status === 'pending' ? '待处理' : '已确认' }}</span>
                    <small v-if="alert.acknowledged_at" class="note">{{ eventDate(alert.acknowledged_at) }} <span v-if="alert.note">· {{ alert.note }}</span></small></td>
                  <td v-if="!staticPreview"><button v-if="alert.status === 'pending'" class="text-button" @click="openAlert(alert)">确认告警</button><span v-else class="muted">—</span></td>
                </tr>
                <tr v-if="!alerts.length"><td :colspan="staticPreview ? 5 : 6" class="empty">{{ busy ? '正在读取告警…' : '暂无匹配告警' }}</td></tr>
              </tbody>
            </table>
          </div>
        </section>

        <template v-if="view === 'imports'">
          <section class="card import-card">
            <div class="card-head">
              <div><h2>{{ staticPreview ? '演示 CSV' : '上传流记录' }}</h2><p>{{ staticPreview ? '3 条合成流记录，其中 1 条会在本地版触发高优先级告警。' : '支持 UTF-8 CSV，单次最多 20,000 条，请求大小上限 5 MiB。' }}</p></div>
              <a class="text-button" :href="sampleHref">下载演示 CSV ↓</a>
            </div>
            <label v-if="!staticPreview" class="drop" :class="{ dragging: drag }" @dragover.prevent="drag = true" @dragleave.prevent="drag = false"
              @drop.prevent="drag = false; selectFile($event.dataTransfer.files[0])">
              <input ref="fileInput" class="sr-only" type="file" accept=".csv,text/csv" aria-label="选择 CSV 文件" @change="selectFile($event.target.files[0])">
              <strong>{{ file ? file.name : '选择或拖入 CSV 文件' }}</strong>
              <span>{{ file ? bytes(file.size) : '点击浏览本地文件，或拖入此区域' }}</span>
            </label>
            <div v-if="!staticPreview" class="import-actions"><button class="button primary" :disabled="!file || uploading" @click="upload">{{ uploading ? '正在导入…' : '开始导入' }}</button></div>
            <p v-if="importResult" class="feedback success" role="status">导入成功 · 新增 {{ importResult.inserted }} 条 · 重复跳过 {{ importResult.duplicates }} 条</p>
            <p v-if="importError" class="feedback danger" role="alert">{{ importError }}</p>
          </section>
          <section class="card table-card">
            <div class="card-head"><div><h2>导入历史</h2><p>最近 25 次成功导入</p></div></div>
            <div class="table-wrap"><table>
              <thead><tr><th>文件或来源</th><th>新增记录</th><th>重复跳过</th><th>导入时间</th></tr></thead>
              <tbody>
                <tr v-for="batch in imports" :key="batch.id"><td>{{ batch.filename }}</td><td>{{ count(batch.inserted) }}</td><td>{{ count(batch.duplicates) }}</td><td class="muted">{{ eventDate(batch.imported_at) }}</td></tr>
                <tr v-if="!imports.length"><td colspan="4" class="empty">{{ busy ? '正在读取记录…' : '暂无导入记录' }}</td></tr>
              </tbody>
            </table></div>
          </section>
        </template>
      </main>
    </div>

    <dialog ref="modal" class="modal" aria-labelledby="ack-title" @cancel="saving && $event.preventDefault()">
      <form v-if="selected" @submit.prevent="acknowledge">
        <h2 id="ack-title">确认流量告警</h2>
        <p>{{ selected.a_ip }} → {{ selected.b_ip }} · {{ bytes(selected.bytes) }}</p>
        <label for="ack-note">处置备注（选填）</label>
        <textarea id="ack-note" ref="noteInput" v-model="note" rows="3" maxlength="120" placeholder="例如：已核对为计划内数据传输"></textarea>
        <p v-if="ackError" class="feedback danger" role="alert">{{ ackError }}</p>
        <div class="dialog-actions">
          <button type="button" class="button secondary" :disabled="saving" @click="modal.close()">取消</button>
          <button type="submit" class="button primary" :disabled="saving">{{ saving ? '正在保存…' : '确认并保存' }}</button>
        </div>
      </form>
    </dialog>
  </div>
</template>
