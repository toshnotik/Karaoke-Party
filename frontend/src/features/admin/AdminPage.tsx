import { Alert, Button, Form, Input, InputNumber, Modal, Popconfirm, Select, Spin, Table } from 'antd'
import { useCallback, useEffect, useState } from 'react'
import { Navigate, useLocation, useNavigate } from 'react-router-dom'
import { ApiError, apiRequest } from '../../api/client'
import styles from './AdminPage.module.scss'

type SongFields = {
  title: string; artist: string; year: number | null; audio_file: string
  preview_start: number; preview_duration: number
  chorus_start: number | null; chorus_duration: number | null
}
type Song = SongFields & { id: string; created_at: string; updated_at: string }
type Media = { name: string; used: boolean }
const key = 'karaoke-admin-token'
const defaults = { preview_start: 30, preview_duration: 8, chorus_start: null, chorus_duration: null }

function request<T>(path: string, token: string, method = 'GET', body?: object) {
  return apiRequest<T>(`/api/admin${path}`, {
    method,
    headers: { Authorization: `Bearer ${token}`, 'Content-Type': 'application/json' },
    body: body === undefined ? undefined : JSON.stringify(body),
  })
}

export function AdminPage() {
  const { pathname } = useLocation()
  const navigate = useNavigate()
  const [token, setToken] = useState(() => sessionStorage.getItem(key) ?? '')
  const [songs, setSongs] = useState<Song[]>([])
  const [files, setFiles] = useState<Media[]>([])
  const [query, setQuery] = useState('')
  const [error, setError] = useState('')
  const [busy, setBusy] = useState(false)
  const [loading, setLoading] = useState(true)
  const [editing, setEditing] = useState<Song | null | undefined>(undefined)
  const [form] = Form.useForm<SongFields>()
  const loginPage = pathname === '/admin/login'
  const fail = useCallback((cause: unknown, expire = true) => {
    if (expire && cause instanceof ApiError && cause.status === 401) {
      sessionStorage.removeItem(key)
      setToken('')
      setEditing(undefined)
    }
    setError(cause instanceof Error ? cause.message : 'Не удалось выполнить запрос')
  }, [])
  const load = useCallback(async () => {
    const [catalog, media] = await Promise.all([
      request<Song[]>('/songs', token), request<Media[]>('/media/files', token),
    ])
    setSongs(catalog)
    setFiles(media)
  }, [token])

  useEffect(() => {
    if (!token || loginPage) return
    void request('/me', token).then(load).catch(fail).finally(() => setLoading(false))
  }, [token, loginPage, load, fail])

  async function login({ password }: { password: string }) {
    setBusy(true)
    setError('')
    try {
      const session = await request<{ token: string }>('/login', '', 'POST', { password })
      sessionStorage.setItem(key, session.token)
      setLoading(true)
      setToken(session.token)
      navigate('/admin', { replace: true })
    } catch (cause) { fail(cause, false) }
    finally { setBusy(false) }
  }

  async function mutate(path: string, method: string, data?: object) {
    setBusy(true)
    setError('')
    try {
      await request(path, token, method, data)
      setEditing(undefined)
      await load()
    } catch (cause) { fail(cause) }
    finally { setBusy(false) }
  }

  function edit(song: Song | null) {
    setError('')
    setEditing(song)
    form.resetFields()
    form.setFieldsValue(song ? {
      title: song.title, artist: song.artist, year: song.year, audio_file: song.audio_file,
      preview_start: song.preview_start, preview_duration: song.preview_duration,
      chorus_start: song.chorus_start, chorus_duration: song.chorus_duration,
    } : defaults)
  }

  if (!token && !loginPage) return <Navigate to="/admin/login" replace />
  if (loginPage) return (
    <main className={styles.page}>
      <h1>Вход администратора</h1>
      {error && <Alert type="error" title={error} />}
      <Form layout="vertical" onFinish={(fields) => void login(fields)}>
        <Form.Item label="Пароль" name="password" rules={[{ required: true }]}>
          <Input.Password autoComplete="current-password" />
        </Form.Item>
        <Button type="primary" htmlType="submit" loading={busy}>Войти</Button>
      </Form>
    </main>
  )

  const visible = songs.filter(({ title, artist }) =>
    `${title} ${artist}`.toLocaleLowerCase().includes(query.trim().toLocaleLowerCase()))
  return (
    <main className={styles.page}>
      <header className={styles.toolbar}>
        <h1>Музыкальный каталог</h1>
        <Button loading={busy} onClick={() => {
          setBusy(true)
          void request('/logout', token, 'POST').then(() => {
            sessionStorage.removeItem(key)
            setToken('')
            setError('')
          }).catch(fail).finally(() => setBusy(false))
        }}>Выйти</Button>
      </header>
      {error && <Alert type="error" title={error} />}
      {loading ? <Spin /> : <>
        <div className={styles.toolbar}>
          <Input.Search aria-label="Поиск песен" placeholder="Название или исполнитель" value={query} onChange={(event) => setQuery(event.target.value)} />
          <span>Всего: {songs.length}</span>
          <Button type="primary" disabled={busy} onClick={() => edit(null)}>Добавить песню</Button>
        </div>
        <Table<Song> size="small" rowKey="id" dataSource={visible} pagination={{ pageSize: 10 }}
          columns={[
            { title: 'Название', dataIndex: 'title', sorter: (a, b) => a.title.localeCompare(b.title) },
            { title: 'Исполнитель', dataIndex: 'artist', sorter: (a, b) => a.artist.localeCompare(b.artist) },
            { title: 'Год', dataIndex: 'year', responsive: ['md'], sorter: (a, b) => (a.year ?? 0) - (b.year ?? 0) },
            { title: 'Файл', dataIndex: 'audio_file', responsive: ['lg'] },
            { title: 'Фрагмент', responsive: ['lg'], render: (_, song) => `${song.preview_start} с / ${song.preview_duration} с` },
            { title: 'Припев', responsive: ['lg'], render: (_, song) => song.chorus_start == null ? '—' : `${song.chorus_start} с / ${song.chorus_duration} с` },
            { title: 'Действия', render: (_, song) => <div className={styles.actions}>
              <Button size="small" disabled={busy} onClick={() => edit(song)}>Изменить</Button>
              <Popconfirm title="Удалить запись о песне?" okText="Удалить" cancelText="Отмена"
                onConfirm={() => mutate(`/songs/${encodeURIComponent(song.id)}`, 'DELETE')}>
                <Button size="small" danger disabled={busy}>Удалить</Button>
              </Popconfirm>
            </div> },
          ]} />
      </>}
      <Modal title={editing ? 'Редактировать песню' : 'Добавить песню'} open={editing !== undefined}
        forceRender confirmLoading={busy} okText="Сохранить" cancelText="Отмена"
        onCancel={() => { if (!busy) setEditing(undefined) }} onOk={() => form.submit()}>
        {error && <Alert type="error" title={error} />}
        <Form form={form} layout="vertical" onFinish={(data) => void mutate(
          editing ? `/songs/${encodeURIComponent(editing.id)}` : '/songs', editing ? 'PATCH' : 'POST', data,
        )}>
          <Form.Item name="title" label="Название" rules={[{ required: true }]}><Input /></Form.Item>
          <Form.Item name="artist" label="Исполнитель" rules={[{ required: true }]}><Input /></Form.Item>
          <Form.Item name="audio_file" label="Аудиофайл" rules={[{ required: true }]}>
            <Select showSearch options={files.map(({ name, used }) => ({
              label: name, value: name, disabled: used && name !== editing?.audio_file,
            }))} />
          </Form.Item>
          {([
            ['year', 'Год', 1], ['preview_start', 'Начало фрагмента, с', 0],
            ['preview_duration', 'Длительность фрагмента, с', 1],
            ['chorus_start', 'Начало припева, с', 0], ['chorus_duration', 'Длительность припева, с', 0.01],
          ] as const).map(([name, label, min]) => <Form.Item key={name} name={name} label={label}
            rules={[{ required: name.startsWith('preview') }]}>
            <InputNumber min={min} precision={name.startsWith('chorus') ? undefined : 0} />
          </Form.Item>)}
        </Form>
      </Modal>
    </main>
  )
}
