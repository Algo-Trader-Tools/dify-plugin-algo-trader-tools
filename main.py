from dify_plugin import DifyPluginEnv, Plugin

# Closing positions before a copier or follower is deleted waits for the terminals (att/client.py READ_TIMEOUT).
plugin = Plugin(DifyPluginEnv(MAX_REQUEST_TIMEOUT=150))

if __name__ == "__main__":
    plugin.run()
