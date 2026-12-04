# Phicomm M1 空气检测仪 Home Assistant 集成

这是斐讯 M1 空气检测仪（悟空 M1 / AirCat）的 Home Assistant 本地集成，已适配
Home Assistant 2026.x 的自定义集成目录结构和模板传感器语法。

不需要斐讯账号，不需要刷机，也不需要拆机。数据只在局域网内传输。

## 工作原理

M1 的固件会一直尝试连接斐讯旧云地址：

```
aircat.phicomm.com:9000
```

斐讯云已经停止服务，所以需要在本地做两件事：

1. 用路由器或本地 DNS 把 `aircat.phicomm.com` 解析到 **Home Assistant 的局域网 IP**；
2. 让 Home Assistant 在本机 `9000/TCP` 端口接收 M1 发来的数据。

```
M1 ──DNS 查询 aircat.phicomm.com──> 路由器 / 本地 DNS
   <──返回 HA 的局域网 IP──────────

M1 ──TCP 9000──> Home Assistant（phicomm_m1 集成）
```

> 只需要重写 `aircat.phicomm.com` 这一个域名，不需要劫持多个域名。
> 这不是修改设备固件，只是让设备把数据发到你自己的服务器。

## 目录结构

```
custom_components/phicomm_m1/
├── __init__.py
├── manifest.json
└── sensor.py

packages/phicomm_m1.yaml
```

## 安装步骤

### 1. 复制自定义集成

把本项目的 `custom_components/phicomm_m1` 整个文件夹复制到 Home Assistant
配置目录下的 `custom_components/` 中：

```
<HA配置目录>/custom_components/phicomm_m1/
```

最终必须存在这些文件：

```
<HA配置目录>/custom_components/phicomm_m1/manifest.json
<HA配置目录>/custom_components/phicomm_m1/__init__.py
<HA配置目录>/custom_components/phicomm_m1/sensor.py
```

不要多套一层目录，例如
`custom_components/phicomm_m1/phicomm_m1/` 是错误的。

### 2. 删除旧版传感器文件

旧版文件是：

```
<HA配置目录>/custom_components/sensor/PhicommAirDetector.py
```

请删除这个文件。如果 `custom_components/sensor/` 目录里没有其他文件，也把
这个空目录删除。

> 旧版 `custom_components/sensor/xxx.py` 的布局在 Home Assistant 0.92 之后
> 已经不再支持，继续保留会报 `Integration 'PhicommAirDetector' not found`。

### 3. 复制 packages 配置

把 `packages/phicomm_m1.yaml` 复制到：

```
<HA配置目录>/packages/phicomm_m1.yaml
```

> 文件名必须全小写。旧文件如果叫 `phicomm_M1.yaml`（大写 `M`），请删除或
> 重命名为 `phicomm_m1.yaml`。使用 `!include_dir_named` 时，包名直接取自
> 文件名，而包名必须是合法 slug；`phicomm_M1` 会报
> `invalid slug phicomm_M1`。

### 4. 修改 configuration.yaml（关键）

在 `configuration.yaml` 中找到 `homeassistant:` 下的 `packages:`，必须使用
`!include_dir_named`：

```yaml
homeassistant:
  packages: !include_dir_named packages
```

**不要使用** `!include_dir_merge_named`。如果当前写的是：

```yaml
homeassistant:
  packages: !include_dir_merge_named packages
```

请改成 `!include_dir_named`，然后重启 Home Assistant。

> 原因：`!include_dir_merge_named` 会把 `phicomm_m1.yaml` 里的每个顶层键
> （`sensor`、`template`、`input_number`、`group`）当成一个独立的包，
> 于是出现以下报错：
>
> - `Invalid package definition 'sensor': expected a mapping`
> - `Integration 'phicomm_m1_led' not found`
> - `Integration 'm1' not found`
> - `Integration 'customize' not found`
>
> 改成 `!include_dir_named` 后，整个 `phicomm_m1.yaml` 才会作为一个名为
> `phicomm_m1` 的包加载。

如果 `configuration.yaml` 里已经有 `homeassistant:`，只需要修改/添加
`packages:` 这一行，不要重复写 `homeassistant:`。

如果 `configuration.yaml` 里使用的是：

```yaml
homeassistant: !include homeassistant.yaml
```

那么 `packages:` 可能在 `homeassistant.yaml` 里，要改那个文件。可以在整个
配置目录里搜索 `include_dir_merge_named`，确保没有第二处。

### 5. 配置 DNS 重写（关键）

把 `aircat.phicomm.com` 解析到 **Home Assistant 主机的局域网 IP**。

> 注意：不是 M1 的 IP，也不是路由器的公网 IP。
> 改 Windows 或手机的 `hosts` 文件没有用，必须改 M1 实际使用的 DNS，
> 通常是路由器下发的 DNS。

#### OpenWrt / iStoreOS（dnsmasq）

SSH 登录路由器后执行（把 `192.168.1.2` 换成 HA 的 IP）：

```bash
uci add_list dhcp.@dnsmasq[0].address='/aircat.phicomm.com/192.168.1.2'
uci commit dhcp
/etc/init.d/dnsmasq restart
```

或者在 `/etc/dnsmasq.conf` 中加入：

```text
address=/aircat.phicomm.com/192.168.1.2
```

#### AdGuard Home

打开 AdGuard Home 管理页面：

```
过滤器 → DNS 重写 → 添加
```

填写：

```text
aircat.phicomm.com → 192.168.1.2
```

#### Pi-hole

打开 Pi-hole 管理页面：

```
Local DNS → DNS Records
```

添加：

```text
Domain: aircat.phicomm.com
IP:     192.168.1.2
```

#### 普通路由器

在路由器管理页面找「DNS 静态解析」「域名过滤」「Hosts」「本地 DNS」之类的
功能，添加：

```text
aircat.phicomm.com    192.168.1.2
```

如果路由器没有这个功能，可以：
- 在局域网里运行 AdGuard Home / dnsmasq，并把路由器的 DHCP DNS 指向它；
- 或者换一个支持 DNS 重写的路由器固件。

#### 验证 DNS 是否生效

在局域网里的电脑上执行：

```bash
nslookup aircat.phicomm.com
```

必须返回 **HA 主机的 IP**。如果返回的是斐讯旧公网 IP，说明重写没有生效。

然后给 M1 断电再上电，让它重新解析域名并连接。

> M1 只支持 2.4G WiFi。如果设备还没有连过 WiFi，需要先用 EasyLink 之类的
> 工具配网；配网成功后路由器后台通常能看到主机名 `Phicomm-AirDetector`。

### 6. 重启并检查

重启 Home Assistant（自定义集成不能只靠重载 YAML 生效）。

然后在「开发者工具 → 状态」中检查：

- `sensor.m1`：M1 本体，状态为 PM2.5，属性包含温度、湿度、甲醛、亮度。
- `sensor.m1_pm25`、`sensor.m1_hcho`、`sensor.m1_temperature`、
  `sensor.m1_humidity`：由 `sensor.m1` 的属性生成的模板传感器。
- `input_number.phicomm_m1_led`：屏幕亮度（0/25/50）。
- `group.m1`：把以上实体组合在一起。

日志中应出现：

```
Phicomm M1 server listening on port 9000
```

如果日志出现：

```
We found a custom integration phicomm_m1 which has not been tested by Home Assistant...
```

这是正常的提示，所有第三方自定义集成都会出现，不影响使用。

### 7. 添加仪表盘卡片

HA 不会自动把实体做成面板，需要手动添加卡片。

打开仪表盘右上角 **编辑仪表盘 → 添加卡片 → 实体（Entities）**，加入：

- `sensor.m1_pm25`
- `sensor.m1_hcho`
- `sensor.m1_temperature`
- `sensor.m1_humidity`
- `input_number.phicomm_m1_led`

也可以直接用 YAML 添加：

```yaml
type: entities
title: 空气检测仪 M1
entities:
  - entity: sensor.m1_pm25
    name: PM2.5
  - entity: sensor.m1_hcho
    name: 甲醛
  - entity: sensor.m1_temperature
    name: 温度
  - entity: sensor.m1_humidity
    name: 湿度
  - entity: input_number.phicomm_m1_led
    name: 屏幕亮度
```

想要更直观的仪表效果，可以再加 Gauge 卡片：

```yaml
type: gauge
entity: sensor.m1_pm25
name: PM2.5
min: 0
max: 500
needle: true
severity:
  green: 0
  yellow: 35
  red: 75
```

## 端口 9000

集成会在 HA 主机的 `0.0.0.0:9000` 上监听 TCP 连接。请确保：

1. 没有其他程序占用 9000 端口；
2. M1 设备能把数据发送到 Home Assistant 主机的 9000 端口；
3. 如果 HA 运行在 Docker 中，需要把容器的 `9000/tcp` 映射到宿主机：

   ```bash
   -p 9000:9000
   ```

   如果 HA 使用 host 网络或 HAOS，通常不需要额外映射。

如果日志出现：

```
Unable to listen on TCP port 9000 ...
```

请先释放 9000 端口，再重启 Home Assistant。

> 安全提示：9000 是明文 TCP 协议，只应在局域网内使用，不要直接暴露到公网。

## 常见问题

| 现象 | 原因与处理 |
| --- | --- |
| 卡片显示“未找到实体” | 实体根本没有创建。先检查 `configuration.yaml` 是否用了 `!include_dir_named`，再检查 `packages/phicomm_m1.yaml` 和 `custom_components/phicomm_m1/` 是否放对位置，最后重启 HA。 |
| 日志出现 `Setup of package 'sensor' ... expected a mapping` | 仍然在使用 `!include_dir_merge_named`，改成 `!include_dir_named`。 |
| 日志出现 `Integration 'phicomm_m1_led' not found` 或 `Integration 'm1' not found` | 同上，包被错误地按顶层键拆分。 |
| 日志出现 `Integration 'phicomm_m1' not found` | 自定义集成没放对位置，或没有重启 HA。 |
| 日志出现 `No module named 'probatio'` | HA 版本过旧，本项目的 schema 代码需要适配；建议升级到 2026.x。 |
| 日志出现 `Unable to listen on TCP port 9000` | 9000 端口被占用，或 Docker 端口映射冲突。 |
| 实体存在但一直是 `unknown` / `unavailable` | DNS 没生效、9000 没监听，或 M1 没有连上来。依次检查 `nslookup aircat.phicomm.com`、HA 日志、端口占用，并给 M1 断电重插。 |
| 日志出现 `invalid slug phicomm_M1` | 包文件名必须全小写：`phicomm_m1.yaml`。 |
| 日志出现 `custom integration ... has not been tested` | 正常的第三方集成提示，可以忽略。 |

## 实体说明

| 实体 | 说明 |
| --- | --- |
| `sensor.m1` | M1 本体，状态是 PM2.5；属性包含 `pm25`、`temperature`、`humidity`、`hcho`、`brightness`。 |
| `sensor.m1_pm25` | PM2.5，单位 µg/m³。 |
| `sensor.m1_hcho` | 甲醛，单位 mg/m³。 |
| `sensor.m1_temperature` | 温度，单位 °C。 |
| `sensor.m1_humidity` | 湿度，单位 %。 |
| `input_number.phicomm_m1_led` | 屏幕亮度，可设置 0/25/50。 |
| `group.m1` | 以上实体的分组。 |

## 兼容性

- 已在 Home Assistant 2026.x 的自定义集成/模板传感器 API 上适配。
- 使用新版 `template:` 语法和 `default_entity_id` 保持原来的实体 ID。
- 需要 Home Assistant 支持 `default_entity_id`（2025 年之后的版本）。
- 不再需要 `custom_components/sensor/PhicommAirDetector.py`。
