import apiClient from './client'

export interface LoginParams {
  email: string
  password: string
}

export interface RegisterParams {
  email: string
  password: string
  display_name: string
  organization_name: string
}

export interface AuthResponse {
  access_token: string
  token_type: string
  user_id: number
  email: string
  display_name: string
  role: string
}

export async function login(params: LoginParams): Promise<AuthResponse> {
  const { data } = await apiClient.post('/auth/login', {
    email: params.email,
    password: params.password,
  })
  return data
}

export async function register(params: RegisterParams): Promise<AuthResponse> {
  const { data } = await apiClient.post('/auth/register', {
    email: params.email,
    password: params.password,
    display_name: params.display_name,
    organization_name: params.organization_name,
  })
  return data
}
