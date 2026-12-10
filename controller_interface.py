class ControllerInterface:

    AVAILABLE_CONTROLLERS = [
        "DQN",
        "FIXED_60",
        "FIXED_80",
        "FIXED_100",
        "FIXED_120"
    ]

    def __init__(self, controller="DQN"):
        if controller not in self.AVAILABLE_CONTROLLERS:
            raise ValueError(
                f"Unsupported controller: {controller}"
            )

        self.controller = controller

    def get_controller(self):
        return self.controller

    def display(self):
        print("Selected controller:", self.controller)


if __name__ == "__main__":

    controller = ControllerInterface("DQN")
    controller.display()