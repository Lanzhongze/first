import { defineStore } from 'pinia'
import { computed, ref } from 'vue'
import http from '@/api/http'

export const useUserStore = defineStore('user', () => {
  const username = ref('')
  const roles = ref([])
  const loaded = ref(false)

  const isAdmin = computed(() => roles.value.includes('admin'))
  const isLoggedIn = computed(() => !!username.value)

  function setLocalSession(name, roleList) {
    username.value = name || ''
    roles.value = Array.isArray(roleList) ? roleList : []
  }

  async function ensureSession(force = false) {
    if (loaded.value && !force) return
    try {
      const res = await http.get('/api/vue/session')
      setLocalSession(res.data?.username, res.data?.roles)
    } catch {
      setLocalSession('', [])
    } finally {
      loaded.value = true
    }
  }

  async function setSession(name, roleList, password = '') {
    const res = await http.post('/api/vue/login', {
      username: name,
      password,
      role: Array.isArray(roleList) ? roleList[0] : '',
    })
    setLocalSession(res.data?.username, res.data?.roles)
    loaded.value = true
  }

  async function logout() {
    try {
      await http.post('/api/vue/logout')
    } finally {
      setLocalSession('', [])
      loaded.value = true
    }
  }

  return { username, roles, loaded, isAdmin, isLoggedIn, ensureSession, setSession, logout }
})
