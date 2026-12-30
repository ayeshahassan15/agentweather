import hopsworks
import config


def connect():
    """Log in to Hopsworks and return the project and its feature store."""
    if not config.HOPSWORKS_API_KEY:
        # without this check, hopsworks would wait forever for someone to type a key
        raise RuntimeError("HOPSWORKS_API_KEY is missing. Add it to .env, or to the GitHub secrets.")
    project = hopsworks.login(
        host=config.HOPSWORKS_HOST,
        project=config.HOPSWORKS_PROJECT,
        api_key_value=config.HOPSWORKS_API_KEY,
    )
    feature_store = project.get_feature_store()
    return project, feature_store


# This part only runs when we run this file directly, as a quick test
if __name__ == "__main__":
    project, fs = connect()
    print("Connected to project:", project.name)
    print("Feature store:", fs.name)