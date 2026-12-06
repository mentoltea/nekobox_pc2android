#!/usr/bin/env python3
import argparse
import base64
import hashlib
import json
import struct
import sys
import tempfile
from pathlib import Path
from uuid import UUID


class QtStore:
    """Читает QDataStream с MD5-ключами из файлов NekoBox для ПК."""

    def __init__(self, data):
        self.data = memoryview(data)
        self.offset = 0

    def take(self, size):
        end = self.offset + size
        if end > len(self.data):
            raise ValueError("обрезанный файл QDataStream")
        value = self.data[self.offset:end]
        self.offset = end
        return value

    def number(self, kind):
        return struct.unpack(">" + kind, self.take(struct.calcsize(">" + kind)))[0]

    def array(self):
        size = self.number("I")
        return self.take(0 if size == 0xFFFFFFFF else size)

    def string(self):
        return self.array().tobytes().decode("utf-16-be")

    def fields(self):
        fields = {}
        while self.offset < len(self.data):
            key = self.array().tobytes()
            if len(key) != 16 or key in fields:
                raise ValueError("неверный ключ QDataStream")
            kind = self.number("B")
            if kind in (0, 1, 3, 9, 11):
                value = self.number({0: "i", 1: "q", 3: "?", 9: "?", 11: "d"}[kind])
            elif kind == 2:
                value = self.string()
            elif kind == 4:
                value = [self.string() for _ in range(self.number("I"))]
            elif kind == 5:
                count = self.number("I")
                value = list(struct.unpack(f">{count}i", self.take(count * 4)))
            elif kind in (6, 10):
                value = QtStore(self.array()).fields()
            elif kind == 12:
                encoded = self.array().tobytes()
                value = struct.unpack_from("<i", encoded, 1)[0] if encoded[:1] == b"\0" else encoded.decode("utf-8")
            else:
                raise ValueError(f"неподдерживаемый тип поля QDataStream ({kind})")
            fields[key] = value
        return fields


def field(record, key, default=None):
    if key in record:
        return record[key]
    return record.get(hashlib.md5(key.encode("utf-8")).digest(), default)


def read_pc_file(path):
    try:
        data = path.read_bytes()
        if data.startswith(b"NekoBox"):
            return QtStore(data[7:]).fields()
        value = json.loads(data.decode("utf-8-sig"))
        if not isinstance(value, dict):
            raise ValueError("ожидался объект JSON")
        return value
    except (OSError, ValueError, struct.error) as error:
        raise ValueError(f"{path}: {error}") from error


def cfg_files(directory):
    return sorted(
        (path for path in directory.glob("*.cfg") if path.stem.isascii() and path.stem.isdecimal()),
        key=lambda path: int(path.stem),
    )


def varint(value):
    encoded = bytearray()
    while value >= 0x80:
        encoded.append((value & 0x7F) | 0x80)
        value >>= 7
    encoded.append(value)
    return bytes(encoded)


def kryo_string(value):
    if value is None:
        return b"\x80"
    if 1 < len(value) <= 32 and value.isascii():
        encoded = value.encode("ascii")
        return encoded[:-1] + bytes([encoded[-1] | 0x80])
    # Kryo кодирует кодовые единицы Java UTF-16, включая пары суррогатов.
    utf16 = value.encode("utf-16-le")
    units = (chr(unit) for (unit,) in struct.iter_unpack("<H", utf16))
    length = len(utf16) // 2 + 1
    prefix = bytes([0x80 | (length & 0x3F) | (0x40 if length >= 64 else 0)])
    if length >= 64:
        prefix += varint(length >> 6)
    return prefix + "".join(units).encode("utf-8", errors="surrogatepass")


def encode_backup_entry(data):
    return base64.urlsafe_b64encode(data).decode("ascii").rstrip("=")


def decode_backup_entry(value):
    if not isinstance(value, str):
        raise ValueError("в бэкапе Android ожидалась строка Base64")
    return base64.b64decode(value + "=" * (-len(value) % 4), altchars=b"-_", validate=True)


def parcel_byte_array(data):
    # Android Parcel.writeByteArray хранит размер и выравнивает данные по 4 байтам.
    return encode_backup_entry(struct.pack("<I", len(data)) + data + bytes(-len(data) % 4))


def build_group(group_id, order, name, ungrouped):
    group = struct.pack("<iqq?", 0, group_id, order, ungrouped)
    return parcel_byte_array(group + kryo_string(name) + struct.pack("<ii", 0, 0))


TRANSPORTS = ("tcp", "http", "grpc", "quic", "httpupgrade", "ws", "xhttp")
PACKET_ENCODINGS = ("", "packetaddr", "xudp")


def enum_value(value, options, label):
    if type(value) is int and 0 <= value < len(options):
        return options[value]
    if value in options:
        return value
    raise ValueError(f"неподдерживаемое значение {label}")


def build_profile(path, profile_id, group_id, order, entity, bean):
    protocol = field(entity, "type")
    if protocol != "vless":
        raise ValueError(f"неподдерживаемый протокол {protocol!r}; поддерживается VLESS")
    stream = field(bean, "stream", {})
    name = field(bean, "name", field(entity, "name", ""))
    address = field(bean, "addr", field(entity, "addr", "")).strip()
    port = field(bean, "port", field(entity, "port"))
    password = field(bean, "pass", "").strip()
    if not address or type(port) is not int or not 1 <= port <= 65535:
        raise ValueError("профиль VLESS должен содержать адрес и корректный порт")
    try:
        UUID(password)
    except ValueError:
        raise ValueError("некорректный UUID профиля VLESS") from None
    if field(bean, "enc", "") not in ("", "none"):
        raise ValueError("формат Android v4 не поддерживает шифрование VLESS")
    network = enum_value(field(stream, "net", "tcp") or "tcp", TRANSPORTS, "net")
    security = field(stream, "sec", "") or "none"
    if security == "reality" or field(stream, "pbk", ""):
        security = "tls"
    if security not in ("none", "tls"):
        raise ValueError(f"неподдерживаемый режим TLS {security!r}")
    host = field(stream, "host", "")
    transport_path = field(stream, "path", "")
    flow = field(bean, "flow", "")
    if flow == "none":
        flow = ""
    if flow == "xtls-rprx-vision-udp443":
        flow = "xtls-rprx-vision"
    packet_encoding = enum_value(field(stream, "pac_enc", ""), PACKET_ENCODINGS, "pac_enc")
    custom_outbound = field(bean, "c_out", "")

    transport = b""
    if network in ("http", "httpupgrade", "ws"):
        transport = kryo_string(host) + kryo_string(transport_path)
    if network == "ws":
        transport += struct.pack("<i", field(stream, "ed_len", 0))
        transport += kryo_string(field(stream, "ed_name", ""))
    if network == "grpc":
        transport = kryo_string(transport_path)
    if network == "xhttp":
        # В образце Android bean v4 хранит только имя транспорта XHTTP.
        # Параметры транспорта передаются через JSON исходящего подключения.
        outbound = json.loads(custom_outbound) if custom_outbound else {}
        if not isinstance(outbound, dict):
            raise ValueError("пользовательский outbound должен быть объектом JSON")
        extra = field(stream, "xhttp_extra", "")
        xhttp = json.loads(extra) if extra else {}
        if not isinstance(xhttp, dict):
            raise ValueError("дополнительные настройки XHTTP должны быть объектом JSON")
        if "xPaddingBytes" in xhttp:
            xhttp.setdefault("x_padding_bytes", xhttp.pop("xPaddingBytes"))
        xhttp.update(type="xhttp", host=host, path=transport_path, mode=field(stream, "xhttp_mode", "") or "auto")
        outbound.setdefault("transport", xhttp)
        custom_outbound = json.dumps(outbound, ensure_ascii=False, separators=(",", ":"))

    tls = b""
    if security == "tls":
        tls = b"".join((
            kryo_string(field(stream, "sni", "")),
            kryo_string(field(stream, "alpn", "")),
            kryo_string(field(stream, "cert", "")),
            struct.pack("<?", field(stream, "insecure", False)),
            kryo_string(field(stream, "utls", "")),
            kryo_string(field(stream, "pbk", "")),
            kryo_string(field(stream, "sid", "")),
        ))

    # Android хранит VLESS как тип VMess (4), где alterId равен -1.
    vless = b"".join((
        struct.pack("<i", 4),
        kryo_string(address),
        struct.pack("<i", port),
        kryo_string(password),
        kryo_string(flow),
        struct.pack("<i", -1),
        kryo_string(network),
        transport,
        kryo_string(security),
        tls,
        struct.pack("<?", field(stream, "enable_ech", False)),
        kryo_string(field(stream, "ech_config", "")),
        struct.pack("<i??iii", PACKET_ENCODINGS.index(packet_encoding), field(bean, "mux", 0) > 0, False, 0, 1, 1),
        kryo_string(name or f"Profile {path.stem}"),
        kryo_string(custom_outbound),
        kryo_string(field(bean, "c_cfg", "")),
    ))
    traffic = field(entity, "traffic", {})
    header = struct.pack(
        "<iqqiqqqii", 0, profile_id, group_id, 4, order,
        field(traffic, "ul", 0), field(traffic, "dl", 0), 0, 0,
    )
    return parcel_byte_array(header + b"\x81\x80" + varint(len(vless)) + vless + b"\0")


def load_backup(path):
    template = json.loads(path.read_text(encoding="utf-8-sig"))
    if not isinstance(template, dict) or type(template.get("version")) is not int or template["version"] != 1:
        raise ValueError("ожидался JSON-бэкап NekoBox для Android версии 1")
    for section in ("groups", "profiles", "rules", "settings"):
        entries = template.get(section, [])
        if not isinstance(entries, list):
            raise ValueError(f"раздел {section} должен быть списком")
        for entry in entries:
            data = decode_backup_entry(entry)
            if section in ("groups", "profiles"):
                size = struct.unpack_from("<I", data)[0]
                if len(data) != 4 + size + (-size % 4) or data[4:8] != bytes(4):
                    raise ValueError(f"неизвестный формат записи Android в разделе {section}")
    return template


def load_pc_settings(settings_dir):
    if not (settings_dir / "profiles").is_dir():
        settings_dir = settings_dir / "settings"
    paths = cfg_files(settings_dir / "profiles")
    if not paths:
        raise ValueError(f"в {settings_dir / 'profiles'} нет конфигураций профилей")

    groups = {}
    membership = {}
    for path in cfg_files(settings_dir / "groups"):
        group = read_pc_file(path)
        group_id = field(group, "id", int(path.stem))
        if group_id < 0 or group_id in groups:
            raise ValueError(f"{path}: некорректный или повторяющийся ID группы")
        members = field(group, "profiles", [])
        groups[group_id] = (field(group, "name", ""), members)
        for profile_id in members:
            membership[profile_id] = group_id
        if field(group, "url", ""):
            print(f"{path.name}: группа подписки переносится как обычная группа.", file=sys.stderr)
    if not groups:
        groups[0] = ("Default", [])

    ids = set()
    grouped = {group_id: {} for group_id in groups}
    default_group = next(iter(groups))
    for path in paths:
        entity = read_pc_file(path)
        profile_id = field(entity, "id", int(path.stem))
        group_id = field(entity, "gid", membership.get(profile_id, default_group))
        if profile_id < 0 or profile_id in ids or group_id not in groups:
            raise ValueError(f"{path}: некорректный ID профиля или группы")
        ids.add(profile_id)
        bean = field(entity, "bean")
        if bean is None:
            bean_path = settings_dir / "beans" / path.name
            bean = read_pc_file(bean_path) if bean_path.is_file() else entity
        grouped[group_id][profile_id] = (path, entity, bean)

    return groups, grouped, ids


def ordered_profile_ids(entries, members):
    profile_ids = dict.fromkeys(profile_id for profile_id in members if profile_id in entries)
    profile_ids.update(dict.fromkeys(entries))
    return profile_ids


def build_backup(settings, template=None, selection=None):
    groups, grouped, ids = settings
    if template is None:
        template = {"version": 1, "rules": [], "settings": []}

    # Сохраняем положительные ID профилей для ссылок в настройках и правилах Android.
    zero_id = max(ids) + 1 if 0 in ids else None
    groups_out = []
    profiles_out = []
    group_ids = groups if selection is None else (key for key in groups if key in selection)
    for order, group_id in enumerate(group_ids):
        name, members = groups[group_id]
        entries = grouped[group_id]
        android_group_id = group_id + 1
        groups_out.append(build_group(android_group_id, order, name or f"Group {group_id}", group_id == 0))
        ordered_profiles = ordered_profile_ids(entries, members)
        if selection is not None:
            ordered_profiles = [key for key in ordered_profiles if key in selection[group_id]]
        for index, profile_id in enumerate(ordered_profiles, start=1):
            path, entity, bean = entries[profile_id]
            try:
                profiles_out.append(build_profile(
                    path, profile_id or zero_id, android_group_id, index, entity, bean,
                ))
            except (TypeError, ValueError, struct.error) as error:
                raise ValueError(f"{path}: {error}") from error
    return {**template, "groups": groups_out, "profiles": profiles_out}


def convert(settings_dir, template):
    return build_backup(load_pc_settings(settings_dir), template)


def write_backup(path, backup):
    path.parent.mkdir(parents=True, exist_ok=True)
    output = tempfile.NamedTemporaryFile(
        mode="w", encoding="utf-8", newline="\n", dir=path.parent, delete=False,
    )
    temporary = Path(output.name)
    try:
        with output:
            json.dump(backup, output, ensure_ascii=False, indent=2)
            output.write("\n")
        temporary.replace(path)
    finally:
        temporary.unlink(missing_ok=True)


def main():
    parser = argparse.ArgumentParser(description="Собирает JSON-бэкап NekoBox для Android из настроек ПК.")
    parser.add_argument("nekobox_dir", type=Path, help="Папка NekoBox для ПК или её папка settings")
    parser.add_argument("template_backup", type=Path, help="Эталонный JSON-бэкап NekoBox для Android")
    parser.add_argument("output_file", type=Path, help="Выходной JSON-файл бэкапа")
    args = parser.parse_args()
    try:
        backup = convert(args.nekobox_dir, load_backup(args.template_backup))
        write_backup(args.output_file, backup)
    except (OSError, ValueError, TypeError, struct.error) as error:
        print(f"Ошибка: {error}", file=sys.stderr)
        return 1
    print(f"Готово: групп {len(backup['groups'])}, профилей {len(backup['profiles'])}. {args.output_file}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
