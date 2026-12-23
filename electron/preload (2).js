const { contextBridge, ipcRenderer } = require("electron");

contextBridge.exposeInMainWorld("api", {
  bookmarks: () => ipcRenderer.invoke("bookmarks:list"),
  addBookmark: (name, url) => ipcRenderer.invoke("bookmarks:add", name, url),
  removeBookmark: (url) => ipcRenderer.invoke("bookmarks:remove", url),
  renameBookmark: (url, name) => ipcRenderer.invoke("bookmarks:rename", url, name),
  openInBrowser: (url) => ipcRenderer.invoke("browser:open", url),
  currentUrl: () => ipcRenderer.invoke("browser:current"),
  showBrowser: (visible, box) => ipcRenderer.send("browser:show", visible, box),
  openExternal: (url) => ipcRenderer.invoke("shell:openExternal", url),
  health: () => ipcRenderer.invoke("sidecar:health"),
  providers: () => ipcRenderer.invoke("sidecar:providers"),
  chat: (payload) => ipcRenderer.invoke("sidecar:chat", payload),
  addKey: (payload) => ipcRenderer.invoke("sidecar:keyAdd", payload),
  deleteKey: (payload) => ipcRenderer.invoke("sidecar:keyDelete", payload),
  testProvider: (payload) => ipcRenderer.invoke("sidecar:test", payload),
});
