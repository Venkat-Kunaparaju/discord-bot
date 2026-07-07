import random


class Helper:
    def __init__(self):
        self.TOP = [
            "Aatrox", "Akali", "Ambessa", "Camille", "Cho'Gath", "Darius", "Diana", "Dr. Mundo", "Fiora",
            "Gangplank", "Garen", "Gnar", "Gragas", "Gwen", "Illaoi", "Irelia", "Jax", "Jayce", "K'Sante",
            "Kayle", "Kennen", "Kled", "Malphite", "Mordekaiser", "Nasus", "Olaf", "Ornn", "Pantheon",
            "Poppy", "Quinn", "Renekton", "Riven", "Rumble", "Sett", "Shen", "Singed", "Sion", "Tahm Kench",
            "Teemo", "Trundle", "Tryndamere", "Udyr", "Urgot", "Vayne", "Volibear", "Warwick", "Wukong",
            "Yasuo", "Yone", "Yorick"
        ]
        self.JUNGLE = [
            "Amumu", "Bel'Veth", "Briar", "Diana", "Dr. Mundo", "Elise", "Evelynn", "Fiddlesticks", "Gragas",
            "Graves", "Hecarim", "Ivern", "Jarvan IV", "Jax", "Karthus", "Kayn", "Kha'Zix", "Kindred",
            "Lee Sin", "Lillia", "Maokai", "Master Yi", "Nidalee", "Nocturne", "Nunu & Willump", "Olaf",
            "Poppy", "Rammus", "Rek'Sai", "Rengar", "Sejuani", "Shaco", "Shyvana", "Skarner", "Taliyah",
            "Trundle", "Udyr", "Vi", "Viego", "Volibear", "Warwick", "Wukong", "Xin Zhao", "Zac"
        ]
        self.MIDDLE = [
            "Ahri", "Akali", "Akshan", "Anivia", "Annie", "Aurelion Sol", "Azir", "Cassiopeia", "Corki",
            "Diana", "Ekko", "Fizz", "Galio", "Hwei", "Irelia", "Jayce", "Kassadin", "Katarina", "LeBlanc",
            "Lissandra", "Lux", "Malzahar", "Mel", "Milio", "Miss Fortune", "Naafiri", "Neeko", "Orianna",
            "Pantheon", "Qiyana", "Quinn", "Rumble", "Ryze", "Seraphine", "Swain", "Sylas", "Syndra", "Taliyah",
            "Talon", "Tristana", "Tryndamere", "Twisted Fate", "Veigar", "Vel'Koz", "Vex", "Viego", "Viktor",
            "Vladimir", "Xerath", "Yasuo", "Yone", "Zed", "Ziggs", "Zoe"
        ]
        self.BOTTOM = [
            "Aphelios", "Ashe", "Caitlyn", "Draven", "Ezreal", "Jhin", "Jinx", "Kai'Sa", "Kalista", "Kog'Maw",
            "Lucian", "Miss Fortune", "Nilah", "Samira", "Senna", "Sivir", "Smolder", "Tristana", "Twitch",
            "Varus", "Vayne", "Xayah", "Zeri", "Ziggs"
        ]
        self.SUPPORT = [
            "Alistar", "Amumu", "Ashe", "Bard", "Blitzcrank", "Brand", "Braum", "Janna", "Karma", "Leona",
            "Lulu", "Lux", "Milio", "Morgana", "Nami", "Nautilus", "Neeko", "Pyke", "Rakan", "Rell",
            "Renata Glasc", "Senna", "Seraphine", "Shaco", "Shen", "Sona", "Soraka", "Swain", "Tahm Kench",
            "Taric", "Thresh", "Vel'Koz", "Xerath", "Yuumi", "Zilean", "Zyra"
        ]

        self.roles = {
            "top": self.TOP,
            "jungle": self.JUNGLE,
            "mid": self.MIDDLE,
            "bot": self.BOTTOM,
            "support": self.SUPPORT,
        }

        self.names = ["Venkat", "Asrith", "Andrew", "Mehul", "Suchit"]

    def get_random_champion(self, role_list):
        return random.choice(role_list)

    def generate_role_champ(self):
        local_names = self.names.copy()
        local_roles = list(self.roles.keys())

        random.shuffle(local_names)
        random.shuffle(local_roles)

        return_list = []
        while local_names and local_roles:
            name = local_names.pop()
            role_name = local_roles.pop()
            champ = self.get_random_champion(self.roles[role_name])
            return_list.append(f"{name} is playing {champ} {role_name}")

        return "\n".join(return_list)

    def get_random_role_champ_for_name(self, name):
        role_name = random.choice(list(self.roles.keys()))
        champ = self.get_random_champion(self.roles[role_name])
        return f"{name} is playing {champ} {role_name}"

    def get_random_role(self):
        return random.choice(list(self.roles.keys()))

    def get_random_champion_for_role(self, role):
        role_lower = role.lower()
        if role_lower in self.roles:
            return random.choice(self.roles[role_lower])
        return None
