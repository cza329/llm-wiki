async function invoke(_cmd, _args) {
  throw new Error(`Tauri invoke() called in server context: ${_cmd}`);
}
async function listen(_event, _handler) {
  return () => {
  };
}
export {
  invoke,
  listen
};
//# sourceMappingURL=tauri-api-core-DyHa02XP.js.map
