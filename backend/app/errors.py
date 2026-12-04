"""Failures while talking to Elexon or Octopus."""


class CollectorError(Exception):
    """The upstream API failed, or its body was not the shape we parse."""
