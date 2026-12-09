'use strict';
// 무대(stage) 렌더러 ↔ 메인 프로세스 다리.
// 렌더러에는 토큰도 파일 접근도 주지 않는다 — 스냅숏은 메인이 HTTP 로 받아 넘긴다.
const { contextBridge, ipcRenderer } = require('electron');

contextBridge.exposeInMainWorld('officeStage', {
  snapshot: () => ipcRenderer.invoke('stage:snapshot'),
  onCast: (handler) => {
    if (typeof handler !== 'function') return;
    ipcRenderer.on('stage:cast', (_event, payload) => handler(payload));
  }
});
