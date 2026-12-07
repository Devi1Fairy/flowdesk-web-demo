let dataset

function loadPreview() {
  if (!dataset) {
    dataset = fetch(import.meta.env.BASE_URL + 'preview.json').then(response => {
      if (!response.ok) throw new Error('样例数据加载失败（HTTP ' + response.status + '）')
      return response.json()
    }).catch(error => {
      dataset = undefined
      throw error
    })
  }
  return dataset
}

export async function previewApi(path, options) {
  if (options?.method && options.method !== 'GET') throw new Error('在线预览仅供查看')
  const data = await loadPreview()
  const url = new URL(path, location.href)
  const params = url.searchParams
  switch (url.pathname) {
    case '/api/overview':
      return data.overview[params.get('hours') || '24']
    case '/api/flows': {
      const protocol = params.get('protocol')
      const query = params.get('q') || ''
      const rows = data.flows.filter(row =>
        (!protocol || row.protocol === protocol) && (row.a_ip.includes(query) || row.b_ip.includes(query)))
      const pageSize = 8
      const pages = Math.max(1, Math.ceil(rows.length / pageSize))
      const page = Math.max(1, Math.min(Number(params.get('page')) || 1, pages))
      return { items: rows.slice((page - 1) * pageSize, page * pageSize), total: rows.length, page, pages }
    }
    case '/api/alerts': {
      const status = params.get('status')
      return { items: data.alerts.items.filter(row => !status || row.status === status) }
    }
    case '/api/imports':
      return data.imports
    default:
      throw new Error('预览页面不支持此操作')
  }
}
