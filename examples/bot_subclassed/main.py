"""This is a basic bot example that you can copy-paste for quick usage, it's recommended to copy the whole `bot_subclassed` folder.

This example is somewhat based on https://github.com/PerpetualPossum/fluxer-py-template, check that out!

Feel free to delete this docstring once you copy the code :)

Happy coding!
"""

from bot import MyBot
import os

bot = MyBot(command_prefix=os.getenv("PREFIX", "!"))

# Run the bot, the MyBot class automatically loads the cogs in the setup_hook method, so we don't need to do anything else here
if __name__ == "__main__":
    # Read the token from the FLUXER_TOKEN environment variable, so it never ends up in your code or in git.
    # bot.run() sets up coloured console logging (rich output when `fluxer.py[rich]` is installed).
    # root_logger=True makes your own loggers, like the ones in the cogs, print through it too.
    bot.run(
        os.environ["FLUXER_TOKEN"],
        log_level=os.getenv("LOG_LEVEL", "INFO"),
        root_logger=True,
    )
