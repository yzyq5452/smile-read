// 微笑伴读（SmileRead）远程音频部署配置
// 1. 本地双击 index.html（file://）或本地预览（localhost / 127.0.0.1）时，默认自动读取本地 ./starread_data/audio/
// 2. 线上网页部署且 audioBaseUrl 留空时，会自动隐藏朗读按钮，避免音频尚未上传前出现 404
// 3. 当全部 643 篇录音生成完毕并上传至独立的 EdgeOne Pages 音频项目（或其他 CDN/对象存储）后，
//    只需将 audioBaseUrl 改为你的音频站点地址（如 'https://smile-read-audio.edgeone.app'，末尾不加斜杠），
//    提交并推送到 GitHub 即可让线上网站立即开启全量语音朗读！
window.STARREAD_CONFIG = {
  audioBaseUrl: '',
  // 如需在本地 localhost 测试远程音频，可临时改为 true
  preferRemoteOnLocal: false,
};
