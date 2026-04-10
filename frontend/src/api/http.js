import axios from 'axios'
import { ElMessage } from 'element-plus'

const http = axios.create({
  baseURL: '',
  timeout: 60000,
  withCredentials: true,
  headers: { 'X-Requested-With': 'XMLHttpRequest' },
})

http.interceptors.response.use(
  (res) => res,
  (err) => {
    const status = err.response?.status
    const msg = err.response?.data?.message || err.message || '请求失败'
    if (status === 401) {
      const next = encodeURIComponent(window.location.hash?.replace(/^#/, '') || '/')
      window.location.href = `/vue/#/login?next=${next}`
      return Promise.reject(err)
    }
    if (status >= 500) {
      ElMessage.error(msg)
    }
    return Promise.reject(err)
  }
)

export default http
