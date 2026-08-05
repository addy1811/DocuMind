import axios from "axios";  

const api = axios.create({
    baseURL : '/api',
    timeout : 60000,
})

api.interceptors.request.use((config) => {
    const token = localStorage.getItem('token')
    if (token) {
        config.headers.Authorization = `Bearer ${token}`
    }
    return config
})

api.interceptors.response.use(
    (res) => res,
    (err) => {
        if (err.response?.status === 401) {
            localStorage.removeItem('token')
        }
        return Promise.reject(err)
    }
)

export const registerUser = async(name, email, password) => {
    const res = await api.post('/auth/register', { name, email, password })
    return res.data
}

export const loginUser = async(email, password) => {
    const res = await api.post('/auth/login', { email, password })
    return res.data
}

export const getCurrentUser = async() => {
    const res = await api.get('/auth/me')
    return res.data
}

export const uploadDocument = async(file) => {
    const formData = new FormData()
    formData.append('file', file)
    const res = await api.post('/doc/upload', formData , {
        headers: { 'Content-Type' :'multipart/form-data'}
    })
    return res.data
}

export const listDocument = async() => {
    const res = await api.get('/doc/')
    return res.data

}

export const deleteDocument = async(docId) => {
    const res = await api.delete(`/doc/${docId}`)
     return res.data
}

export const askQuestion = async(docId , question) => {
    const res = await api.post('/chat/ask' , {
        doc_id : docId , question })
        return res.data
 }

export const getChatHistory = async(docId) => {
    const res = await api.get(`/chat/history/${docId}`)
    return res.data
}

export const clearChatHistory = async(docId) => {
    const res = await api.delete(`/chat/history/${docId}`)
    return res.data
}

export const healthCheck = async () => {
    const res = await api.get('/health')
    return res.data
  }