import { configureStore, createSlice, type PayloadAction } from '@reduxjs/toolkit'
import { useDispatch, useSelector } from 'react-redux'
import { api } from './api'
import type { Trace } from './types'

const shell = createSlice({
  name: 'shell',
  initialState: {
    theme: (localStorage.getItem('axiom-theme') === 'light' ? 'light' : 'dark') as 'light' | 'dark',
    collapsed: localStorage.getItem('axiom-sidebar') === 'collapsed',
    trace: null as Trace | null,
    stage: null as string | null,
  },
  reducers: {
    setTheme: (state, action: PayloadAction<'light' | 'dark'>) => { state.theme = action.payload },
    toggleSidebar: (state) => { state.collapsed = !state.collapsed },
    setTrace: (state, action: PayloadAction<Trace | null>) => { state.trace = action.payload },
    setStage: (state, action: PayloadAction<string | null>) => { state.stage = action.payload },
  },
})
export const {setTheme, toggleSidebar, setTrace, setStage} = shell.actions
export const store = configureStore({
  reducer: { shell: shell.reducer, [api.reducerPath]: api.reducer },
  middleware: (gdm) => gdm().concat(api.middleware),
})
export const useAppDispatch = useDispatch.withTypes<typeof store.dispatch>()
export const useAppSelector = useSelector.withTypes<ReturnType<typeof store.getState>>()
