import logging
import re


class RedactOAuthQuery(logging.Filter):
    def filter(self, record):
        record.msg = re.sub(r"(/api/(?:tickets/gmail|calendar/google)/callback/)\?[^\s\"]*", r"\1?[redacted]", record.getMessage())
        record.args = ()
        return True
