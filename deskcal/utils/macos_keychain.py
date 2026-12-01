"""Store the user's Gist token in the macOS login keychain."""

from Security import (
    SecCopyErrorMessageString,
    SecItemAdd,
    SecItemCopyMatching,
    SecItemUpdate,
    errSecDuplicateItem,
    errSecItemNotFound,
    errSecSuccess,
    kSecAttrAccount,
    kSecAttrService,
    kSecClass,
    kSecClassGenericPassword,
    kSecReturnData,
    kSecValueData,
)

TOKEN_QUERY = {
    kSecClass: kSecClassGenericPassword,
    kSecAttrService: "io.github.ShawnXu01.DeskToDo",
    kSecAttrAccount: "github-gist-token",
}


def _check(status: int) -> None:
    if status != errSecSuccess:
        raise OSError(status, str(SecCopyErrorMessageString(status, None)))


def read_token() -> str | None:
    status, data = SecItemCopyMatching({**TOKEN_QUERY, kSecReturnData: True}, None)
    if status == errSecItemNotFound:
        return None
    _check(status)
    return bytes(data).decode("utf-8")


def write_token(token: str) -> None:
    data = {kSecValueData: token.encode("utf-8")}
    status, _ = SecItemAdd({**TOKEN_QUERY, **data}, None)
    if status == errSecDuplicateItem:
        status = SecItemUpdate(TOKEN_QUERY, data)
    _check(status)
