import axios from 'axios'

const apiClient = axios.create({
  baseURL: '/api/v1',
  timeout: 30000,
})

apiClient.interceptors.response.use(
  (response) => response,
  (error) => {
    const detail = error?.response?.data?.detail
    if (Array.isArray(detail)) {
      error.response.data.detail = detail
        .map((item: any) => item?.msg || String(item))
        .join('；')
    }
    return Promise.reject(error)
  },
)

export default apiClient
