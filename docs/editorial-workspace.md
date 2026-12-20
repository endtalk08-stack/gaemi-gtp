# Editorial three-panel workspace

This draft changes the preview only. There is no production deploy.

- The shared broadcast shell mounts only the existing news widget. Open/collapse the left and right columns independently. Only the center is open initially; drafts/hidden articles are in a dedicated dialog. The chat, quote catalog, and market loaders are absent.
- 글쓰기 and 기사 수정 open an on-demand article dialog. The protected editorial API, roles, routine draft/publication flow, retention and photo handling are unchanged. Hidden articles remain recoverable. Some feed records cannot be matched to existing edit targets and do not show an edit button. No signup or member privileges have been introduced.
- Editorial Play reads locally in the Editorial tab using the existing speech, subtitle, and character renderer. The default is one article; selected article details always read one article. Editorial stores its own voice/mode choices. The draft removes the cross-tab relay and does not change the broadcast tab's queue, running state, preferences, or layout.
- No recording or Shorts panel is added. Capture the Editorial window separately if needed; OBS desktop/system-audio capture can still pick up both tabs on the same computer. Isolate video and audio sources in OBS/OS before recording or simulcasting. No OBS or YouTube commands are invoked here.
- Use /editorial?editorial-demo=1 on the Pages PR alias to see a labelled sample with storage mutations disabled. Test the layout and independent playback locally. Real voice relies on the operator's existing local TTS service. The routine browser integration check uses mocked TTS, not an active broadcast.

### Shared layout

Editorial uses the same app CSS, workspace shell state, two panel resizers, widget dock renderer, title-drag and placement engine as the broadcast page. The central chat subtree is absent. Open the destination panel, then drag the widget's title into that panel, or use the placement dropdown (including on touch devices). Desktop resize and position persist under editorial-only keys. There is no cross-page storage migration from broadcast. Future administrator widget components can be registered in the editorial-only catalog; their rendering is intentionally separate from quote and chart widgets. The shared dock starts only after access succeeds (or a deliberately requested fixture on an approved preview host).

### Shorts

Open an article in the normal news widget. Its existing subject, market, issue and taxonomy feed the Shorts widget; the detail action «쇼츠로 보기» brings it into view. No article data or prices are generated or typed by hand. Size and optional rate are the only manual inputs. A rate changes the card tone and is omitted when blank. The two exact design sizes use the same 9:16 shape and are scaled to the monitor in «캡처 화면»; the capture tool sets the exported file's actual resolution. Click the full-screen card to start/stop or Escape to leave full-screen. No recorder, uploader, broker or market fetch is started by this widget. It says only the selected article once and puts the original speaking character inside its frame without a second caption. Audio uses the existing local voice engine; preview browser verification uses a mock, not the production PC.
