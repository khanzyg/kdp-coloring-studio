'use strict';
// 무대(stage) 렌더러 ↔ 메인 프로세스 다리.
// 렌더러에는 토큰도 파일 접근도 주지 않는다 — 스냅숏·상세·명령은 메인이 HTTP 로 처리한다.
// 무대는 file://(origin null)이라 서버가 직접 쓰기를 거절하므로, 쓰기는 반드시 이 다리를 지난다.
const { contextBridge, ipcRenderer } = require('electron');

contextBridge.exposeInMainWorld('officeStage', {
  // 읽기
  snapshot: (args) => ipcRenderer.invoke('stage:snapshot', args || {}),
  jobDetail: (jobId) => ipcRenderer.invoke('stage:job', jobId),
  onCast: (handler) => {
    if (typeof handler !== 'function') return;
    ipcRenderer.on('stage:cast', (_event, payload) => handler(payload));
  },

  // 쓰기(화이트리스트: cancel · retry · board.get · board.reply)
  cancel: (jobId) => ipcRenderer.invoke('stage:command', { op: 'cancel', jobId }),
  retry: (args) => ipcRenderer.invoke('stage:command', {
    op: 'retry',
    jobId: (args && args.jobId) || '',
    agent: (args && args.agent) || ''
  }),
  boardGet: (topicId) => ipcRenderer.invoke('stage:command', { op: 'board.get', topicId }),
  boardReply: (args) => ipcRenderer.invoke('stage:command', {
    op: 'board.reply',
    topicId: (args && args.topicId) || '',
    text: (args && args.text) || ''
  }),

  // 회의록 폴더 열기
  openArchive: (args) => ipcRenderer.invoke('stage:archive', args || {})
});
