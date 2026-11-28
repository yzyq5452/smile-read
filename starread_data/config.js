// 微笑伴读（SmileRead）远程音频部署配置
// 1. 本地双击 index.html（file://）或本地预览（localhost / 127.0.0.1）时，默认自动读取本地 ./starread_data/audio/
// 2. 线上网页与安卓端默认从以下永久免费 HTTPS 地址拉取全量 643 篇 MP3 录音
// （如后续在 EdgeOne 绑定了自定义域名，只需将此地址改为你的自定义域名即可）
window.STARREAD_CONFIG = {
  // 按中国大陆直连实测速度与 Range 稳定性排序的音频镜像列表（失败或超时自动顺延下一节点）
  audioBaseUrls: [
    'https://fastly.jsdelivr.net/gh/yzyq5452/smile-read-audio@main',
    'https://cdn.jsdmirror.com/gh/yzyq5452/smile-read-audio@main',
    'https://v6.gh-proxy.org/https://raw.githubusercontent.com/yzyq5452/smile-read-audio/main',
    'https://gh-proxy.org/https://raw.githubusercontent.com/yzyq5452/smile-read-audio/main',
    'https://gh-proxy.com/https://raw.githubusercontent.com/yzyq5452/smile-read-audio/main',
    'https://hk.gh-proxy.com/https://raw.githubusercontent.com/yzyq5452/smile-read-audio/main',
    'https://yzyq5452.github.io/smile-read-audio',
  ],
  // 兼容旧版配置字段（保留作为最终兜底）
  audioBaseUrl: 'https://yzyq5452.github.io/smile-read-audio',
  // 如需在本地 localhost 测试远程音频，可临时改为 true
  preferRemoteOnLocal: false,
};
