# -*- coding: utf-8 -*-

"""
mygeotab.cli
~~~~~~~~~~~~

Console utilities for working with the MyGeotab API.
"""

from __future__ import annotations

import configparser
import os
import os.path
import stat
import sys
from typing import Any

import click

import mygeotab

from . import API, __title__, __version__, dates
from .api import Credentials
from .exceptions import AuthenticationException


class Session(object):
    """The console session object."""

    def __init__(self) -> None:
        """Initialize the console session object."""
        self.credentials: Credentials | None = None

    @staticmethod
    def _get_config_file() -> str:
        config_path = click.get_app_dir(__title__)
        if not os.path.exists(config_path):
            os.makedirs(config_path)
        # Restrict the directory so only the owner can read/write/traverse it.
        # This prevents other local users from enumerating or accessing session files.
        os.chmod(config_path, stat.S_IRWXU)  # 0700
        return os.path.join(config_path, "config.ini")

    @staticmethod
    def _section_name(database: str | None) -> str:
        return "session:{0}".format(database)

    @staticmethod
    def session_names(config: configparser.ConfigParser | None) -> list[str]:
        if not config:
            return []
        names: list[str] = []
        section_names = config.sections()
        for name in section_names:
            if ":" in name:
                names.append(name.split(":")[-1])
        return names

    def save(self) -> None:
        if not self.credentials:
            return
        config = configparser.ConfigParser()
        config.read(self._get_config_file())
        database = self.credentials.database

        section_name = self._section_name(database)
        if section_name not in config.sections():
            config.add_section(section_name)
        config.set(section_name, "username", self.credentials.username)
        config.set(section_name, "session_id", self.credentials.session_id)
        config.set(section_name, "database", self.credentials.database)
        config.set(section_name, "server", self.credentials.server)

        config_file = self._get_config_file()
        with open(config_file, "w") as configfile:
            config.write(configfile)
        # Restrict the session file so only the owner can read/write it.
        os.chmod(config_file, stat.S_IRUSR | stat.S_IWUSR)  # 0600

    def load(self, name: str | None = None) -> None:
        config = configparser.ConfigParser()
        config.read(self._get_config_file())
        try:
            if name is None:
                sections = config.sections()
                if len(sections) < 1:
                    self.credentials = None
                    return
                section_name = sections[-1]
            else:
                section_name = self._section_name(name)
            username = config.get(section_name, "username")
            session_id = config.get(section_name, "session_id")
            database = config.get(section_name, "database")
            server = config.get(section_name, "server")
            self.credentials = Credentials(username, session_id, database, server)
        except configparser.NoSectionError:
            self.credentials = None
        except configparser.NoOptionError:
            self.credentials = None

    def get_sessions(self) -> list[str]:
        config = configparser.ConfigParser()
        config.read(self._get_config_file())
        return self.session_names(config)

    def get_api(self) -> API | None:
        if self.credentials:
            return API.from_credentials(self.credentials)
        return None

    def login(
        self,
        username: str,
        password: str | None = None,
        database: str | None = None,
        server: str | None = None,
    ) -> None:
        if server:
            api = API(username=username, password=password, database=database, server=server)
        else:
            api = API(username=username, password=password, database=database)
        self.credentials = api.authenticate()
        self.save()

    def logout(self) -> None:
        if self.credentials:
            database = self.credentials.database
            section_name = self._section_name(database)
            config = configparser.ConfigParser()
            config.read(self._get_config_file())
            config.remove_section(section_name)
            config_file = self._get_config_file()
            with open(config_file, "w") as configfile:
                config.write(configfile)
            os.chmod(config_file, stat.S_IRUSR | stat.S_IWUSR)  # 0600
        self.credentials = None


def login(
    session: Session,
    user: str | None,
    password: str | None,
    database: str | None = None,
    server: str | None = None,
) -> API | None:
    """Logs into a MyGeotab server and stores the returned credentials.

    :param session: The current Session object.
    :param user: The username used for MyGeotab servers. Usually an email address.
    :param password: The password associated with the username. Optional if `session_id` is provided.
    :param database: The database or company name. Optional as this usually gets resolved upon authentication.
    :param server: The server ie. my23.geotab.com. Optional as this usually gets resolved upon authentication.
    """
    if not user:
        user = click.prompt("Username", type=str)
    if not password:
        password = click.prompt("Password", hide_input=True, type=str)
    try:
        with click.progressbar(length=1, label="Logging in...") as progressbar:
            session.login(user, password, database, server)
            progressbar.update(1)
        if session.credentials:
            click.echo("Logged in as: %s" % session.credentials)
            session.load(database)
        return session.get_api()
    except AuthenticationException:
        click.echo("Incorrect credentials. Please try again.")
        sys.exit(0)


def list_active_sessions(session: Session) -> None:
    active_sessions = session.get_sessions()
    if not active_sessions:
        click.echo("(No active sessions)")
        return
    for active_session in active_sessions:
        click.echo(active_session)


@click.group(invoke_without_command=True, help="Lists and manages active session credentials")
@click.option("--list", "-l", is_flag=True, help="Display active sessions")
@click.pass_obj
def sessions(session: Session, list: bool) -> None:
    """Shows the current logged in sessions.

    :param session: The current Session object.
    """
    if list:
        list_active_sessions(session)
        return
    ctx = click.get_current_context()
    if ctx.invoked_subcommand is None:
        click.echo(ctx.get_help())
        ctx.exit()


@click.command(help="Log out from a MyGeotab server")
@click.argument("database", nargs=1, required=True)
@click.pass_obj
def remove(session: Session, database: str) -> None:
    """Removes a session from the saved credentials.

    :param session: The current Session object.
    :param database: The database name to log out from.
    """
    session.load(database)
    session.logout()
    list_active_sessions(session)


@click.command(help="Launch an interactive MyGeotab console")
@click.argument("database", nargs=1, required=False)
@click.option("--user", "-u")
@click.option("--password", "-p")
@click.option("--server", default=None, help="The server (ie. my4.geotab.com)")
@click.pass_obj
def console(
    session: Session,
    database: str | None = None,
    user: str | None = None,
    password: str | None = None,
    server: str | None = None,
) -> None:
    """An interactive Python API console for MyGeotab

    If either IPython or ptpython are installed, it will launch an interactive console using those libraries instead of
    the built-in Python console. Using IPython or ptpython has numerous advantages over the stock Python console,
    including: colors, pretty printing, command auto-completion, and more.

    By default, all library objects are available as locals in the script, with 'myg' being the active API object.

    :param session: The current Session object.
    :param database: The database name to open a console to.
    :param user: The username used for MyGeotab servers. Usually an email address.
    :param password: The password associated with the username. Optional if `session_id` is provided.
    :param server: The server ie. my23.geotab.com. Optional as this usually gets resolved upon authentication.
    """
    local_vars = _populate_locals(database, password, server, session, user)
    myg_console_version = "MyGeotab Console {0}".format(__version__)
    version = "{0} [Python {1}]".format(myg_console_version, sys.version.replace("\n", ""))
    auth_line = ("Logged in as: %s" % session.credentials) if session.credentials else "Not logged in"
    banner = "\n".join([version, auth_line])
    try:
        from ptpython.repl import embed

        def configure(repl: Any) -> None:
            repl.prompt_style = "ipython"

        embed(
            globals=globals(),
            locals=local_vars,
            title="{0}. {1}".format(myg_console_version, auth_line),
            configure=configure,
        )
    except ImportError:
        try:
            from IPython import embed

            embed(banner1=banner, user_ns=local_vars, colors="neutral")
        except ImportError:
            import code

            code.interact(banner, local=local_vars)


@click.group()
@click.version_option()
@click.pass_context
def main(ctx: click.Context) -> None:
    """MyGeotab Python SDK command line tools.

    You probably want to use the `console` command.

    Session tokens are stored in an owner-only config file
    (~/.config/mygeotab-python/config.ini on Linux,
    ~/Library/Application Support/mygeotab-python/config.ini on macOS).
    To remove a saved session run: myg sessions remove <database>
    """
    ctx.obj = Session()
    try:
        ctx.obj.load()
    except IOError:
        pass


def _populate_locals(
    database: str | None,
    password: str | None,
    server: str | None,
    session: Session,
    user: str | None,
) -> dict[str, Any]:
    if not session.credentials:
        login(session, user, password, database, server)
    session.load(database)
    api = session.get_api()
    if not api:
        # This DB hasn't been logged into before
        api = login(session, user, password, database, server)
    try:
        api.get("User", name=session.credentials.username)  # type: ignore[union-attr]
    except AuthenticationException:
        # Credentials expired, try logging in again
        click.echo("Your session has expired. Please login again.")
        api = login(session, user, password, database, server)
    return dict(myg=api, mygeotab=mygeotab, dates=dates)


main.add_command(console)
sessions.add_command(remove)
main.add_command(sessions)

if __name__ == "__main__":
    main()
