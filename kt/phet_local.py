"""Compatibility patches for the supplied 2012 HTML sources, served locally.

Original upstream files stay untouched. No downloads or remote runtime are used.
"""
import re
from pathlib import Path

ZH = {
    'Masses & Springs 2.04': '质量与弹簧', 'Masses & Springs': '质量与弹簧',
    'Masses & Springs (prototype)': '质量与弹簧', 'About Masses & Springs': '关于质量与弹簧',
    'friction': '阻尼', 'none': '无', 'lots': '大', 'soft': '软', 'hard': '硬',
    'Earth': '地球', 'Moon': '月球', 'Jupiter': '木星', 'Planet X': '未知星球',
    'gravity': '重力', 'Gravity': '重力', 'spring softness': '弹簧软硬',
    'Spring Softness': '弹簧软硬', 'Show Help': '显示帮助', 'Hide Help': '隐藏帮助',
    'Pull mass sideways': '向侧面拖动物体', 'to detach from spring': '即可从弹簧上取下',
    'gram': '克', 'KE': '动能', 'PEGrav': '重力势能', 'PEelas': '弹性势能',
    'Thermal': '内能', 'Total': '总计', 'Total E': '总能量', 'Energy of': '弹簧能量',
    'Energy': '能量', 'energy': '能量', 'Sound': '声音', 'sound': '声音',
    'Timer': '秒表', 'timer': '秒表', 'Start': '开始', 'Stop': '停止', 'Reset': '重置',
    'start': '开始', 'stop': '停止', 'reset': '重置', 'Pause': '暂停', 'Resume': '继续',
    'About..': '关于', 'Software agreement': '软件许可', 'Ok': '确定', 'OK': '确定',
    'Close': '关闭', 'Build an Atom': '搭建原子', 'Periodic Table': '元素周期表',
    'Symbol': '原子符号', 'Mass Number': '质量数', 'Net Charge': '净电荷',
    'Protons': '质子', 'Neutrons': '中子', 'Electrons': '电子',
    'protons': '质子', 'neutrons': '中子', 'electrons': '电子',
    'Proton': '质子', 'Neutron': '中子', 'Electron': '电子',
    'Stable': '稳定', 'Unstable': '不稳定', 'Neutral Atom': '中性原子',
    'Positive Ion': '正离子', 'Negative Ion': '负离子', 'Element': '元素',
    'Energy Skate Park: Basics': '能量滑板公园：基础',
    '1/16 time': '十六分之一速', '1/4 time': '四分之一速', 'real time': '正常速度',
    'Hang me!': '把我挂上去', 'No Show': '不显示', 'Paused': '已暂停',
    'Show Energy of': '显示弹簧能量', 'Stopwatch': '秒表',
    'draggable reference line': '可拖动参考线', 'draggable ruler': '可拖动刻度尺',
    'draggable timer': '可拖动秒表', 'pause': '暂停', 'start/pause': '开始／暂停',
    'softness spring 3': '第三根弹簧软硬', '50 cm': '50 厘米',
    'Hydrogen': '氢', 'Helium': '氦', 'Lithium': '锂', 'Beryllium': '铍',
    'Boron': '硼', 'Carbon': '碳', 'Nitrogen': '氮', 'Oxygen': '氧',
    'Fluorine': '氟', 'Neon': '氖',
}


def adapt_asset(path: Path) -> tuple[str, str] | None:
    suffix = path.suffix.lower()
    if suffix not in ('.html', '.js'):
        return None
    text = path.read_text('utf-8-sig')
    normalized = path.as_posix()
    if normalized.endswith('/view/PrototypeDialog.js'):
        return 'define([], function(){return {init:function(){}};});', 'text/javascript'
    if normalized.endswith('/util/WebsocketRefresh.js'):
        return 'define([], function(){return {listenForRefresh:function(){}};});', 'text/javascript'
    if normalized.endswith('/analytics/Analytics.js'):
        return 'define([],function(){function A(){} A.prototype.log=function(){};return A;});', 'text/javascript'
    if normalized.endswith('/view/Tab.js') and '/energy-skate-park/' in normalized:
        text = text.replace('document.body.appendChild( stats.domElement );', '')
        return text, 'text/javascript'
    if suffix == '.html':
        # Remove prototype tracking and dialogs. Load only existing local files.
        text = re.sub(r'<script\b[^>]*src=[\'"][^\'"]*analytics/google-analytics\.js[\'"][^>]*>\s*</script>', '', text)
        text = text.replace('http://code.jquery.com/mobile/1.2.0/jquery.mobile-1.2.0.min.css',
                            '../../contrib/jquery.mobile-1.2.0/jquery.mobile-1.2.0.css')
        if '/energy-skate-park/' in normalized:
            text = text.replace('<head>', '<head><title>能量滑板公园</title>')
            text = text.replace('<script type="text/javascript" src="dist/release/require.js"></script>', '')
            text = text.replace('<script src="../../contrib/require-2.1.2.js"></script>',
                                '<script data-main="js/config.js" src="../../contrib/require-2.1.2.js"></script>')
        text = re.sub(r'(<html\b)(?![^>]*\blang=)', r'\1 lang="zh-CN"', text, count=1)
        for original, chinese in sorted(ZH.items(), key=lambda pair: -len(pair[0])):
            text = text.replace('>'+original+'<', '>'+chinese+'<')
            text = text.replace('value="'+original+'"', 'value="'+chinese+'"')
        # Same-origin script translates dynamic DOM labels without touching physics.
        text = text.replace('</body>', '<style>#prototype-dialog-overlay{display:none!important}text{font-family:Arial,"Microsoft YaHei",sans-serif}</style><script src="/lab-zh.js"></script></body>')
        return text, 'text/html'
    if '/build-an-atom/' in normalized:
        for original, chinese in ZH.items():
            for quote in ('"', "'"):
                text = text.replace(quote+original+quote, quote+chinese+quote)
        return text, 'text/javascript'
    return None
